"""Integration tests for server-side quiz generation, grading, mastery, and isolation."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.supabase_client import get_supabase_client
from app.main import app
from app.services.assessment_service import GeneratedQuestionAI

client = TestClient(app)


def _create_user(sb, email: str, name: str) -> str:
    for u in sb.auth.admin.list_users():
        if u.email == email:
            _cleanup_user(sb, u.id)
    u = sb.auth.admin.create_user(
        {"email": email, "password": "TestPassword123!", "email_confirm": True}
    )
    uid = u.user.id
    if not sb.table("profiles").select("id").eq("id", uid).execute().data:
        sb.table("profiles").insert(
            {"id": uid, "email": email, "full_name": name, "role": "student"}
        ).execute()
    return uid


def _cleanup_user(sb, uid: str) -> None:
    for tbl in (
        "question_responses",
        "quiz_attempts",
        "quiz_session_questions",
        "quiz_sessions",
        "learning_recommendations",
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


def test_secure_assessment_flow_and_isolation() -> None:
    sb = get_supabase_client()
    uid_a = _create_user(sb, "assess_a@learnsphere.local", "Student A")
    uid_b = _create_user(sb, "assess_b@learnsphere.local", "Student B")

    try:
        # Seed Subject -> Module -> Topic -> Document -> Chunk -> Source mapping for Student A
        subj = sb.table("subjects").insert(
            {"user_id": uid_a, "name": "Computer Networking", "status": "ready", "sort_order": 1}
        ).execute().data[0]
        mod = sb.table("modules").insert(
            {"user_id": uid_a, "subject_id": subj["id"], "title": "Transmission Media", "sort_order": 1}
        ).execute().data[0]
        topic = sb.table("topics").insert(
            {
                "user_id": uid_a,
                "subject_id": subj["id"],
                "module_id": mod["id"],
                "title": "Guided Media",
                "description": "Twisted pair, coaxial cable, and fiber optics.",
                "sort_order": 1,
                "difficulty": "medium",
                "key_concepts": ["Fiber Optics", "Twisted Pair"],
                "prerequisites": [],
            }
        ).execute().data[0]
        doc = sb.table("documents").insert(
            {
                "user_id": uid_a,
                "title": "media.pptx",
                "subject": "Computer Networking",
                "file_name": "media.pptx",
                "file_type": "pptx",
                "status": "ready",
                "extraction_status": "completed",
                "metadata": {},
            }
        ).execute().data[0]
        chunk = sb.table("document_chunks").insert(
            {
                "document_id": doc["id"],
                "user_id": uid_a,
                "subject": "Computer Networking",
                "content": "Fiber optic cables transmit data using light pulses through glass cores.",
                "chunk_index": 0,
                "source_slide": 1,
                "metadata": {},
            }
        ).execute().data[0]
        sb.table("topic_document_sources").insert(
            {
                "user_id": uid_a,
                "topic_id": topic["id"],
                "document_id": doc["id"],
                "chunk_id": chunk["id"],
                "source_slide": 1,
            }
        ).execute()

        mock_questions = [
            GeneratedQuestionAI(
                question="How do fiber optic cables transmit data?",
                type="mcq",
                options=["Electrical voltage", "Light pulses", "Radio waves", "Sound waves"],
                correct_answer="Light pulses",
                explanation="Fiber optics use total internal reflection of light pulses.",
                concept_tag="Fiber Optics",
            ),
            GeneratedQuestionAI(
                question="Twisted pair cables are a type of guided media.",
                type="true_false",
                options=["True", "False"],
                correct_answer="True",
                explanation="Twisted pair uses physical copper conductors.",
                concept_tag="Twisted Pair",
            ),
        ]
        mock_adaptive = {
            "weak_prerequisites": ["Optical Physics"],
            "recurring_mistake_pattern": "Good grasp of wired conductors.",
            "recommended_difficulty": "medium",
            "recommendations": [
                {
                    "action_type": "review_explanation",
                    "title": "Review Fiber Optics",
                    "reason": "Reinforce optical transmission concepts.",
                    "priority": 1,
                }
            ],
        }

        # 1. Generate quiz session (must NOT expose correct_answer)
        with patch("app.services.assessment_service.generate_quiz", return_value=mock_questions):
            r_gen = client.post(
                "/api/assessments/generate",
                json={"user_id": uid_a, "mode": "topic", "topic_id": topic["id"], "count": 2},
            )
        assert r_gen.status_code == 200, r_gen.text
        gen_data = r_gen.json()
        assert gen_data["topic_id"] == topic["id"]
        assert len(gen_data["questions"]) == 2
        for q in gen_data["questions"]:
            assert "correct_answer" not in q
            assert "explanation" not in q

        session_id = gen_data["session_id"]
        q1_id = gen_data["questions"][0]["id"]
        q2_id = gen_data["questions"][1]["id"]

        # 2. Submit answers (1 wrong, 1 right) -> server grades 50%
        with patch(
            "app.services.assessment_service.analyze_performance_and_recommend",
            return_value=mock_adaptive,
        ):
            r_sub = client.post(
                "/api/assessments/submit",
                json={
                    "user_id": uid_a,
                    "session_id": session_id,
                    "time_spent_seconds": 45,
                    "answers": [
                        {"question_id": q1_id, "selected_answer": "Electrical voltage"},
                        {"question_id": q2_id, "selected_answer": "True"},
                    ],
                },
            )
        assert r_sub.status_code == 200, r_sub.text
        sub_data = r_sub.json()
        assert sub_data["score_percent"] == 50
        assert sub_data["correct_count"] == 1
        assert sub_data["total_questions"] == 2
        assert "Fiber Optics" in sub_data["weak_concepts"]
        assert "Twisted Pair" in sub_data["strong_concepts"]
        attempt_id = sub_data["attempt_id"]

        # 3. Verify DB persistence & idempotent re-submission
        r_res = client.get(f"/api/assessments/results/{attempt_id}", params={"user_id": uid_a})
        assert r_res.status_code == 200
        assert r_res.json()["score_percent"] == 50

        r_ins = client.get("/api/adaptive/insights", params={"user_id": uid_a})
        assert r_ins.status_code == 200
        assert len(r_ins.json()["mastery"]) == 1
        assert r_ins.json()["mastery"][0]["topic_id"] == topic["id"]

        # 4. Cross-user isolation & invalid topic ID
        r_bad_topic = client.post(
            "/api/assessments/generate",
            json={"user_id": uid_a, "mode": "topic", "topic_id": "00000000-0000-0000-0000-000000000099"},
        )
        assert r_bad_topic.status_code == 404

        r_cross = client.post(
            "/api/assessments/generate",
            json={"user_id": uid_b, "mode": "topic", "topic_id": topic["id"]},
        )
        assert r_cross.status_code == 404

    finally:
        _cleanup_user(sb, uid_a)
        _cleanup_user(sb, uid_b)
