"""Automated tests 1-10 for multi-user isolation, idempotency, concurrency, and retry safety."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.supabase_client import get_supabase_client
from app.main import app
from app.models.schemas import (
    LearningHierarchyAI,
    ModuleAI,
    SourceReferenceAI,
    SubjectAI,
    TopicOutlineAI,
)
from app.services.intelligence_pipeline import (
    create_processing_job,
    run_intelligence_pipeline,
)

client = TestClient(app)


def _create_test_student(sb, email: str, name: str) -> str:
    # Clean up if leftover from an interrupted run
    existing = [u for u in sb.auth.admin.list_users() if u.email == email]
    for u in existing:
        _cleanup_student(sb, u.id)
    u = sb.auth.admin.create_user(
        {"email": email, "password": "TestPassword123!", "email_confirm": True}
    )
    uid = u.user.id
    if not sb.table("profiles").select("id").eq("id", uid).execute().data:
        sb.table("profiles").insert(
            {"id": uid, "email": email, "full_name": name, "role": "student"}
        ).execute()
    return uid


def _cleanup_student(sb, uid: str) -> None:
    for tbl in (
        "topic_mastery",
        "topic_document_sources",
        "topic_summaries",
        "topics",
        "modules",
        "subjects",
        "document_chunks",
        "documents",
        "processing_jobs",
        "profiles",
    ):
        sb.table(tbl).delete().eq("user_id" if tbl != "profiles" else "id", uid).execute()
    try:
        sb.auth.admin.delete_user(uid)
    except Exception:
        pass


def _seed_doc(sb, uid: str, filename: str, text: str) -> str:
    doc_row = (
        sb.table("documents")
        .insert(
            {
                "user_id": uid,
                "title": filename,
                "subject": "General",
                "file_name": filename,
                "file_type": "txt",
                "raw_text": text,
                "status": "ready",
                "extraction_status": "completed",
                "metadata": {"chunk_count": 1},
            }
        )
        .execute()
        .data[0]
    )
    doc_id = doc_row["id"]
    sb.table("document_chunks").insert(
        {
            "document_id": doc_id,
            "user_id": uid,
            "subject": "General",
            "content": text,
            "chunk_index": 0,
            "source_page": 1,
            "metadata": {"source_filename": filename},
        }
    ).execute()
    return doc_id


def _hierarchy(doc_id: str, doc_name: str, topic_titles: list[str]) -> LearningHierarchyAI:
    return LearningHierarchyAI(
        subjects=[
            SubjectAI(
                subject_title="Computer Networking",
                description="Networking principles and protocols",
                modules=[
                    ModuleAI(
                        module_title="Physical Layer and Transmission Media",
                        description="Transmission fundamentals",
                        order_index=1,
                        topics=[
                            TopicOutlineAI(
                                topic_title=title,
                                short_description=f"Overview of {title}",
                                difficulty="medium",
                                subtopics=[],
                                key_concepts=[title],
                                sources=[
                                    SourceReferenceAI(
                                        document_id=doc_id,
                                        document_name=doc_name,
                                        page_numbers=[1],
                                        slide_numbers=[],
                                    )
                                ],
                            )
                            for title in topic_titles
                        ],
                    )
                ],
            )
        ]
    )


def test_multiuser_idempotency_and_isolation_suite() -> None:
    sb = get_supabase_client()
    uid_a = _create_test_student(sb, "student_a_iso@learnsphere.local", "Student A")
    uid_b = _create_test_student(sb, "student_b_iso@learnsphere.local", "Student B")

    try:
        doc_a1 = _seed_doc(sb, uid_a, "cn_part1.txt", "OSI Model and TCP/IP layers.")
        doc_b1 = _seed_doc(sb, uid_b, "cn_student_b.txt", "OSI Model for Student B.")

        # TEST 1: Student A analyzes Computer Networking for the first time
        h_a1 = _hierarchy(doc_a1, "cn_part1.txt", ["OSI Model", "TCP/IP Stack"])
        with patch(
            "app.services.intelligence_pipeline.generate_structured_json",
            return_value=(h_a1, "gemini-3.5-flash-lite"),
        ):
            job1 = create_processing_job(uid_a, [doc_a1])
            res1 = run_intelligence_pipeline(job1["id"], uid_a, [doc_a1])
            assert res1["status"] == "completed"

        subjs_a = sb.table("subjects").select("*").eq("user_id", uid_a).execute().data
        mods_a = sb.table("modules").select("*").eq("user_id", uid_a).execute().data
        tops_a = sb.table("topics").select("*").eq("user_id", uid_a).execute().data
        assert len(subjs_a) == 1
        assert subjs_a[0]["name"] == "Computer Networking"
        assert len(mods_a) == 1
        assert len(tops_a) == 2
        orig_subj_id = subjs_a[0]["id"]
        orig_mod_id = mods_a[0]["id"]
        orig_topic_ids = {t["title"]: t["id"] for t in tops_a}

        # TEST 2 & TEST 9: Student A analyzes same documents again -> stable IDs, no duplicates
        with patch(
            "app.services.intelligence_pipeline.generate_structured_json",
            return_value=(h_a1, "gemini-3.5-flash-lite"),
        ):
            job2 = create_processing_job(uid_a, [doc_a1])
            run_intelligence_pipeline(job2["id"], uid_a, [doc_a1])

        subjs_a2 = sb.table("subjects").select("id").eq("user_id", uid_a).execute().data
        mods_a2 = sb.table("modules").select("id").eq("user_id", uid_a).execute().data
        tops_a2 = sb.table("topics").select("id, title").eq("user_id", uid_a).execute().data
        assert len(subjs_a2) == 1 and subjs_a2[0]["id"] == orig_subj_id
        assert len(mods_a2) == 1 and mods_a2[0]["id"] == orig_mod_id
        assert {t["title"]: t["id"] for t in tops_a2} == orig_topic_ids

        # TEST 3 & TEST 10: Student A uploads additional notes with a genuinely new topic
        doc_a2 = _seed_doc(sb, uid_a, "cn_part2.txt", "Guided Transmission Media: Fiber Optics.")
        h_a2 = _hierarchy(doc_a2, "cn_part2.txt", ["OSI Model", "Fiber Optic Media"])
        with patch(
            "app.services.intelligence_pipeline.generate_structured_json",
            return_value=(h_a2, "gemini-3.5-flash-lite"),
        ):
            job3 = create_processing_job(uid_a, [doc_a2])
            run_intelligence_pipeline(job3["id"], uid_a, [doc_a2])

        tops_a3 = sb.table("topics").select("id, title").eq("user_id", uid_a).execute().data
        assert len(tops_a3) == 3
        assert {"OSI Model", "TCP/IP Stack", "Fiber Optic Media"} == {t["title"] for t in tops_a3}

        # TEST 4: Student B analyzes Computer Networking -> separate subject record
        h_b1 = _hierarchy(doc_b1, "cn_student_b.txt", ["OSI Model"])
        with patch(
            "app.services.intelligence_pipeline.generate_structured_json",
            return_value=(h_b1, "gemini-3.5-flash-lite"),
        ):
            job_b = create_processing_job(uid_b, [doc_b1])
            run_intelligence_pipeline(job_b["id"], uid_b, [doc_b1])

        subjs_b = sb.table("subjects").select("id, name").eq("user_id", uid_b).execute().data
        assert len(subjs_b) == 1
        assert subjs_b[0]["id"] != orig_subj_id

        # TEST 8: Student A attempts to access Student B's topic -> Access denied (404)
        topic_b_id = sb.table("topics").select("id").eq("user_id", uid_b).execute().data[0]["id"]
        r_cross = client.get(f"/api/topics/{topic_b_id}/learning-content", params={"user_id": uid_a})
        assert r_cross.status_code == 404

        # TEST 5: Two simultaneous analysis requests for Student A -> no duplicate or crash
        def _run_concurrent():
            with patch(
                "app.services.intelligence_pipeline.generate_structured_json",
                return_value=(h_a1, "gemini-3.5-flash-lite"),
            ):
                j = create_processing_job(uid_a, [doc_a1])
                return run_intelligence_pipeline(j["id"], uid_a, [doc_a1])

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_run_concurrent)
            f2 = pool.submit(_run_concurrent)
            assert f1.result()["status"] == "completed"
            assert f2.result()["status"] == "completed"

        assert len(sb.table("subjects").select("id").eq("user_id", uid_a).execute().data) == 1

        # TEST 6 & TEST 7: Gemini succeeds, DB persistence fails -> retry resumes WITHOUT calling Gemini again
        h_a3 = _hierarchy(doc_a2, "cn_part2.txt", ["Coaxial Cable"])
        gemini_calls = {"count": 0}

        def _counting_gemini(*_args, **_kwargs):
            gemini_calls["count"] += 1
            return (h_a3, "gemini-3.5-flash-lite")

        job_fail = create_processing_job(uid_a, [doc_a2])
        with (
            patch("app.services.intelligence_pipeline.generate_structured_json", side_effect=_counting_gemini),
            patch("app.services.intelligence_pipeline._get_or_create_topic", side_effect=RuntimeError("Simulated DB failure")),
        ):
            with pytest.raises(RuntimeError, match="Simulated DB failure"):
                run_intelligence_pipeline(job_fail["id"], uid_a, [doc_a2])

        assert gemini_calls["count"] == 1
        failed_job = sb.table("processing_jobs").select("*").eq("id", job_fail["id"]).single().execute().data
        assert failed_job["status"] == "failed"
        assert failed_job["metadata"].get("cached_hierarchy") is not None

        # Now retry the failed job -> Gemini should NOT be called again (count remains 1)!
        with patch("app.services.intelligence_pipeline.generate_structured_json", side_effect=_counting_gemini):
            r_retry = client.post(
                f"/api/jobs/{job_fail['id']}/retry",
                params={"user_id": uid_a, "run_async": False},
            )
            assert r_retry.status_code in (200, 202), r_retry.text
            assert r_retry.json()["status"] == "completed"

        assert gemini_calls["count"] == 1
        tops_final = sb.table("topics").select("title").eq("user_id", uid_a).execute().data
        assert "Coaxial Cable" in {t["title"] for t in tops_final}

    finally:
        _cleanup_student(sb, uid_a)
        _cleanup_student(sb, uid_b)
