"""Tests for integrated per-topic Agentic Tutor, quiz weakness loading, and shared bulk context."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services import tutor_engine, tutor_service


class _FakeQuery:
    """Minimal Supabase-like query builder over in-memory tables."""

    def __init__(self, rows: list[dict]):
        self._rows = rows
        self._filters: list[tuple[str, str, object]] = []
        self._order_col: str | None = None
        self._order_desc: bool = False
        self._limit_n: int | None = None
        self._update_payload: dict | None = None
        self._insert_payload: object | None = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, col: str, val: object):
        self._filters.append(("eq", col, val))
        return self

    def in_(self, col: str, vals: list):
        self._filters.append(("in", col, set(vals)))
        return self

    def order(self, col: str, desc: bool = False):
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n: int):
        self._limit_n = n
        return self

    def insert(self, payload):
        self._insert_payload = payload
        return self

    def update(self, payload: dict):
        self._update_payload = payload
        return self

    def _matches(self, row: dict) -> bool:
        for op, col, val in self._filters:
            if op == "eq" and row.get(col) != val:
                return False
            if op == "in" and row.get(col) not in val:  # type: ignore[operator]
                return False
        return True

    def execute(self):
        if self._insert_payload is not None:
            items = self._insert_payload if isinstance(self._insert_payload, list) else [self._insert_payload]
            inserted = []
            for item in items:
                row = {"id": str(uuid4()), **item}
                self._rows.append(row)
                inserted.append(row)
            return SimpleNamespace(data=inserted, count=len(inserted))

        matched = [r for r in self._rows if self._matches(r)]
        if self._update_payload is not None:
            for r in matched:
                r.update(self._update_payload)
            return SimpleNamespace(data=matched, count=len(matched))

        if self._order_col:
            matched = sorted(
                matched,
                key=lambda r: (r.get(self._order_col) is None, r.get(self._order_col) or ""),
                reverse=self._order_desc,
            )
        if self._limit_n is not None:
            matched = matched[: self._limit_n]
        return SimpleNamespace(data=matched, count=len(matched))


class _FakeSupabase:
    def __init__(self, tables: dict[str, list[dict]]):
        self.tables = tables

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self.tables.setdefault(name, []))


class IntegratedTutorTests(unittest.TestCase):
    def setUp(self):
        tutor_service.clear_tutor_sessions()
        self.user_a = str(uuid4())
        self.user_b = str(uuid4())
        self.subj_id = str(uuid4())
        self.mod_id = str(uuid4())
        self.topic_tcp = str(uuid4())
        self.topic_osi = str(uuid4())
        self.topic_no_quiz = str(uuid4())
        self.doc1_id = str(uuid4())
        self.doc2_id = str(uuid4())
        self.chunk1_id = str(uuid4())
        self.chunk2_id = str(uuid4())
        self.attempt_tcp_id = str(uuid4())
        self.attempt_osi_id = str(uuid4())

        self.fake_sb = _FakeSupabase(
            {
                "subjects": [
                    {"id": self.subj_id, "user_id": self.user_a, "name": "Computer Networks"},
                ],
                "modules": [
                    {"id": self.mod_id, "user_id": self.user_a, "subject_id": self.subj_id, "title": "Core Protocols"},
                ],
                "topics": [
                    {
                        "id": self.topic_tcp,
                        "user_id": self.user_a,
                        "subject_id": self.subj_id,
                        "module_id": self.mod_id,
                        "title": "TCP Handshake",
                        "description": "Connection setup and flow control",
                        "difficulty": "medium",
                        "key_concepts": ["Three-Way Handshake", "Flow Control"],
                        "sort_order": 1,
                    },
                    {
                        "id": self.topic_osi,
                        "user_id": self.user_a,
                        "subject_id": self.subj_id,
                        "module_id": self.mod_id,
                        "title": "OSI Model",
                        "description": "Layered networking architecture",
                        "difficulty": "easy",
                        "key_concepts": ["OSI Layers"],
                        "sort_order": 2,
                    },
                    {
                        "id": self.topic_no_quiz,
                        "user_id": self.user_a,
                        "subject_id": self.subj_id,
                        "module_id": self.mod_id,
                        "title": "DNS Resolution",
                        "description": "Domain name lookup",
                        "difficulty": "easy",
                        "key_concepts": ["Recursive Resolver"],
                        "sort_order": 3,
                    },
                ],
                "documents": [
                    {
                        "id": self.doc1_id,
                        "user_id": self.user_a,
                        "file_name": "transport_notes.pdf",
                        "title": "transport_notes",
                        "subject": "Computer Networks",
                        "status": "ready",
                        "created_at": "2026-12-01T10:00:00Z",
                    },
                    {
                        "id": self.doc2_id,
                        "user_id": self.user_a,
                        "file_name": "osi_slides.pptx",
                        "title": "osi_slides",
                        "subject": "Computer Networks",
                        "status": "ready",
                        "created_at": "2026-12-01T11:00:00Z",
                    },
                ],
                "document_chunks": [
                    {
                        "id": self.chunk1_id,
                        "document_id": self.doc1_id,
                        "user_id": self.user_a,
                        "subject": "Computer Networks",
                        "content": "TCP uses SYN, SYN-ACK, and ACK in a three-way handshake before data transfer.",
                        "chunk_index": 0,
                        "source_page": 2,
                        "source_slide": None,
                        "metadata": {},
                    },
                    {
                        "id": self.chunk2_id,
                        "document_id": self.doc2_id,
                        "user_id": self.user_a,
                        "subject": "Computer Networks",
                        "content": "The OSI model defines 7 layers from Physical to Application.",
                        "chunk_index": 0,
                        "source_page": None,
                        "source_slide": 4,
                        "metadata": {},
                    },
                ],
                "topic_document_sources": [
                    {
                        "user_id": self.user_a,
                        "topic_id": self.topic_tcp,
                        "document_id": self.doc1_id,
                        "chunk_id": self.chunk1_id,
                        "source_page": 2,
                        "source_slide": None,
                    },
                    {
                        "user_id": self.user_a,
                        "topic_id": self.topic_osi,
                        "document_id": self.doc2_id,
                        "chunk_id": self.chunk2_id,
                        "source_page": None,
                        "source_slide": 4,
                    },
                ],
                "topic_summaries": [
                    {
                        "user_id": self.user_a,
                        "topic_id": self.topic_tcp,
                        "version": 1,
                        "summary_text": "TCP establishes reliable connections using a three-way handshake.",
                        "content": {"topic_overview": "TCP connection setup and sliding window."},
                    }
                ],
                "quiz_attempts": [
                    {
                        "id": self.attempt_tcp_id,
                        "user_id": self.user_a,
                        "topic_id": self.topic_tcp,
                        "topic": "TCP Handshake",
                        "score": 50,
                        "total_questions": 2,
                        "created_at": "2026-12-02T10:00:00Z",
                    },
                    {
                        "id": self.attempt_osi_id,
                        "user_id": self.user_a,
                        "topic_id": self.topic_osi,
                        "topic": "OSI Model",
                        "score": 0,
                        "total_questions": 1,
                        "created_at": "2026-12-02T10:05:00Z",
                    },
                ],
                "question_responses": [
                    {
                        "attempt_id": self.attempt_tcp_id,
                        "user_id": self.user_a,
                        "topic_id": self.topic_tcp,
                        "concept_tag": "Three-Way Handshake",
                        "question_text": "What are the three steps of TCP connection setup?",
                        "user_answer": "SYN and ACK",
                        "correct_answer": "SYN, SYN-ACK, ACK",
                        "is_correct": False,
                        "created_at": "2026-12-02T10:00:01Z",
                    },
                    {
                        "attempt_id": self.attempt_tcp_id,
                        "user_id": self.user_a,
                        "topic_id": self.topic_tcp,
                        "concept_tag": "Flow Control",
                        "question_text": "Which field advertises buffer space?",
                        "user_answer": "rwnd",
                        "correct_answer": "rwnd",
                        "is_correct": True,
                        "created_at": "2026-12-02T10:00:02Z",
                    },
                    {
                        "attempt_id": self.attempt_osi_id,
                        "user_id": self.user_a,
                        "topic_id": self.topic_osi,
                        "concept_tag": "OSI Layers",
                        "question_text": "How many layers does the OSI model have?",
                        "user_answer": "5",
                        "correct_answer": "7",
                        "is_correct": False,
                        "created_at": "2026-12-02T10:05:01Z",
                    },
                ],
                "topic_mastery": [],
            }
        )
        self.client = TestClient(app)

    def _mock_structured(self, prompt: str, response_schema, **_kwargs):
        if response_schema is tutor_engine.VerificationQuestionAI:
            return (
                tutor_engine.VerificationQuestionAI(
                    question="Why does TCP use SYN, SYN-ACK, and ACK?",
                    correct_answer="To verify bidirectional communication and sync sequence numbers.",
                ),
                "mock-model",
            )
        if response_schema is tutor_engine.EvaluationResultAI:
            if "wrong" in prompt.lower():
                return (
                    tutor_engine.EvaluationResultAI(
                        is_correct=False,
                        understanding_score=35,
                        misconception="Missed SYN-ACK step.",
                        feedback="Remember the server must reply with SYN-ACK.",
                    ),
                    "mock-model",
                )
            return (
                tutor_engine.EvaluationResultAI(
                    is_correct=True,
                    understanding_score=90,
                    misconception="",
                    feedback="Great explanation!",
                ),
                "mock-model",
            )
        raise AssertionError(f"Unexpected schema {response_schema}")

    def _mock_text(self, prompt: str, **_kwargs):
        if "Student Question / Doubt:" in prompt:
            return ("Clarification grounded in transport_notes.pdf and osi_slides.pptx.", "mock-model")
        return ("Clear interactive explanation using your uploaded study notes.", "mock-model")

    def test_per_topic_independent_tutors_share_bulk_context_and_master_weak_questions(self):
        with (
            patch("app.services.tutor_context.get_supabase_client", return_value=self.fake_sb),
            patch("app.services.tutor_service.get_supabase_client", return_value=self.fake_sb),
            patch("app.services.tutor_service._persist_sessions"),
            patch("app.services.tutor_engine.generate_structured_json", side_effect=self._mock_structured),
            patch("app.services.tutor_engine.generate_text", side_effect=self._mock_text),
        ):
            # 1. Topics overview reports shared bulk context + topics
            r_topics = self.client.get("/api/tutor/topics", params={"user_id": self.user_a})
            self.assertEqual(r_topics.status_code, 200)
            t_data = r_topics.json()
            self.assertEqual(t_data["shared_document_count"], 2)
            self.assertEqual(t_data["shared_chunk_count"], 2)
            self.assertEqual(len(t_data["topics"]), 3)

            # 2. Topic with no quiz returns no_quiz status unless practice_all_concepts=True
            r_no_quiz = self.client.get(
                "/api/tutor/session",
                params={"user_id": self.user_a, "topic_id": self.topic_no_quiz},
            )
            self.assertEqual(r_no_quiz.status_code, 200)
            self.assertEqual(r_no_quiz.json()["status"], "no_quiz")

            # 3. Start independent tutor for TCP topic -> targets ONLY failed concept "Three-Way Handshake"
            r_tcp = self.client.post(
                "/api/tutor/start",
                json={"user_id": self.user_a, "topic_id": self.topic_tcp},
            )
            self.assertEqual(r_tcp.status_code, 200, r_tcp.text)
            tcp_data = r_tcp.json()
            self.assertEqual(tcp_data["status"], "active")
            self.assertEqual(tcp_data["weak_concepts"], ["Three-Way Handshake"])
            self.assertEqual(tcp_data["shared_document_count"], 2)
            tcp_sid = tcp_data["session_id"]

            # 4. Start independent tutor for OSI topic -> separate session, same shared bulk context
            r_osi = self.client.post(
                "/api/tutor/start",
                json={"user_id": self.user_a, "topic_id": self.topic_osi},
            )
            self.assertEqual(r_osi.status_code, 200)
            osi_data = r_osi.json()
            self.assertNotEqual(osi_data["session_id"], tcp_sid)
            self.assertEqual(osi_data["weak_concepts"], ["OSI Layers"])

            # Verify BOTH sessions share chunks from BOTH bulk uploaded documents
            tcp_ctx = tutor_service._sessions[tcp_sid]["study_context"]
            osi_ctx = tutor_service._sessions[osi_data["session_id"]]["study_context"]
            self.assertIn("transport_notes.pdf", tcp_ctx)
            self.assertIn("osi_slides.pptx", tcp_ctx)
            self.assertIn("osi_slides.pptx", osi_ctx)
            self.assertIn("transport_notes.pdf", osi_ctx)

            # 5. Clarifying question does not affect mastery
            r_ask = self.client.post(
                "/api/tutor/ask",
                json={"user_id": self.user_a, "topic_id": self.topic_tcp, "session_id": tcp_sid, "message": "How does OSI relate?"},
            )
            self.assertEqual(r_ask.status_code, 200)
            self.assertTrue(r_ask.json()["from_uploaded_material"])

            # 6. Wrong answer -> practicing/weak retry; two consecutive strong answers -> mastered & complete
            r_a1 = self.client.post(
                "/api/tutor/answer",
                json={"user_id": self.user_a, "session_id": tcp_sid, "student_answer": "wrong answer"},
            )
            self.assertEqual(r_a1.status_code, 200)
            self.assertFalse(r_a1.json()["is_correct"])
            self.assertEqual(r_a1.json()["status"], "active")

            r_a2 = self.client.post(
                "/api/tutor/answer",
                json={"user_id": self.user_a, "session_id": tcp_sid, "student_answer": "SYN, SYN-ACK, ACK syncs ISNs"},
            )
            self.assertEqual(r_a2.status_code, 200)
            self.assertTrue(r_a2.json()["is_correct"])
            self.assertEqual(r_a2.json()["consecutive_passes"], 1)
            self.assertEqual(r_a2.json()["status"], "active")

            r_a3 = self.client.post(
                "/api/tutor/answer",
                json={"user_id": self.user_a, "session_id": tcp_sid, "student_answer": "Both sides confirm send and receive"},
            )
            self.assertEqual(r_a3.status_code, 200)
            d3 = r_a3.json()
            self.assertEqual(d3["status"], "completed")
            self.assertEqual(d3["concept_status"], "mastered")
            self.assertIsNotNone(d3["report"])
            self.assertTrue(d3["report"]["completed"])

            # Mastery synced to Supabase topic_mastery table
            self.assertEqual(len(self.fake_sb.tables["topic_mastery"]), 1)
            self.assertEqual(self.fake_sb.tables["topic_mastery"][0]["status"], "mastered")

            # 7. User B cannot access User A's session
            r_iso = self.client.get(f"/api/tutor/progress/{tcp_sid}", params={"user_id": self.user_b})
            self.assertEqual(r_iso.status_code, 404)


if __name__ == "__main__":
    unittest.main()
