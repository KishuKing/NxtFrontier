"""End-to-end tests for the Mastery-Based Agentic Tutor workflow."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import evaluator
import main
import question_generator
import tutor_agent
from mastery_manager import init_concept_progress, update_mastery
from services.session_manager import sessions


class FakeGeminiModels:
    """Deterministic fake Gemini models interface for offline testing."""

    def __init__(self):
        self.question_counter = 0

    def generate_content(self, model, contents, config=None):
        prompt = contents

        # 1. Question generator calls with response_mime_type JSON and "Generate ONE conceptual question"
        if "Generate ONE conceptual question" in prompt:
            self.question_counter += 1
            return SimpleNamespace(
                text=json.dumps({
                    "question": f"Conceptual verification question #{self.question_counter}?",
                    "correct_answer": "SYN, SYN-ACK, ACK / reliable explanation",
                })
            )

        # 2. Evaluator calls
        if "You are an educational answer evaluator." in prompt:
            marker = "Student Answer:"
            student_ans = ""
            if marker in prompt:
                student_ans = prompt.split(marker, 1)[1].splitlines()[0].strip().lower()

            if "wrong" in student_ans:
                payload = {
                    "is_correct": False,
                    "understanding_score": 40,
                    "misconception": "Confused the handshake steps.",
                    "feedback": "Not quite; remember all three steps.",
                }
            elif "partial" in student_ans:
                payload = {
                    "is_correct": True,
                    "understanding_score": 70,
                    "misconception": "Missing the final acknowledgment detail.",
                    "feedback": "Partially right, explain the third step too.",
                }
            else:
                payload = {
                    "is_correct": True,
                    "understanding_score": 90,
                    "misconception": "",
                    "feedback": "Great conceptual understanding!",
                }
            return SimpleNamespace(text=json.dumps(payload))

        # 3. Tutor feedback or initial teaching
        if "personalized AI tutor" in prompt:
            return SimpleNamespace(text="Adaptive feedback explanation with a fresh analogy.")

        return SimpleNamespace(text="Initial clear concept explanation using the uploaded study notes.")


class AgenticTutorTests(unittest.TestCase):
    def setUp(self):
        sessions.clear()
        self.fake_models = FakeGeminiModels()
        self.fake_client = SimpleNamespace(models=self.fake_models)
        self.client = TestClient(main.app)

    def test_mastery_manager_rules(self):
        c = init_concept_progress("Three-Way Handshake", initial_accuracy=0.0)
        c = update_mastery(c, {"understanding_score": 45, "is_correct": False, "misconception": "m1"})
        self.assertEqual(c["status"], "weak")
        self.assertEqual(c["consecutive_passes"], 0)

        c = update_mastery(c, {"understanding_score": 70, "is_correct": True, "misconception": ""})
        self.assertEqual(c["status"], "practicing")
        self.assertEqual(c["consecutive_passes"], 0)

        c = update_mastery(c, {"understanding_score": 85, "is_correct": True, "misconception": ""})
        self.assertEqual(c["status"], "practicing")
        self.assertEqual(c["consecutive_passes"], 1)

        # Consecutive pass #2 achieves mastery
        c = update_mastery(c, {"understanding_score": 95, "is_correct": True, "misconception": ""})
        self.assertEqual(c["status"], "mastered")
        self.assertEqual(c["consecutive_passes"], 2)
        self.assertEqual(c["initial_accuracy"], 0.0)

    def test_evaluator_blank_answer_and_fenced_json(self):
        res = evaluator.evaluate_answer("TCP", "Q?", "A", "   ")
        self.assertFalse(res["is_correct"])
        self.assertEqual(res["understanding_score"], 0)

        parsed = evaluator._parse_json_response('```json\n{"is_correct": true, "understanding_score": 88}\n```')
        self.assertTrue(parsed["is_correct"])
        self.assertEqual(parsed["understanding_score"], 88)

    def test_full_mastery_lifecycle_and_report(self):
        with (
            patch.object(tutor_agent, "client", self.fake_client),
            patch.object(evaluator, "client", self.fake_client),
            patch.object(question_generator, "client", self.fake_client),
        ):
            # 1. Start session with dummy osi_001 topic (2 weak concepts)
            start_resp = self.client.post("/api/tutor/start", json={"topic_id": "osi_001"})
            self.assertEqual(start_resp.status_code, 200)
            start_data = start_resp.json()
            sid = start_data["session_id"]
            self.assertEqual(start_data["status"], "active")
            self.assertEqual(start_data["concept"], "Network Devices by Layer")
            self.assertEqual(len(start_data["weak_concepts"]), 2)
            self.assertTrue(start_data["tutor_message"])
            self.assertTrue(start_data["question"])

            # 2. Submit incorrect answer -> adaptive feedback + retry question on same concept
            r1 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "wrong answer"})
            self.assertEqual(r1.status_code, 200)
            d1 = r1.json()
            self.assertFalse(d1["is_correct"])
            self.assertEqual(d1["concept_status"], "weak")
            self.assertEqual(d1["current_concept"], "Network Devices by Layer")
            self.assertIsNone(d1["next_concept"])
            self.assertTrue(d1["next_question"])

            # 3. Submit partially correct answer -> practicing status, stays on same concept
            r2 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "partial answer"})
            self.assertEqual(r2.status_code, 200)
            d2 = r2.json()
            self.assertEqual(d2["understanding_score"], 70)
            self.assertEqual(d2["concept_status"], "practicing")
            self.assertEqual(d2["current_concept"], "Network Devices by Layer")

            # 4. Submit 1st strong answer -> consecutive_passes = 1, still practicing
            r3 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "routers work at layer 3 using IP"})
            self.assertEqual(r3.status_code, 200)
            d3 = r3.json()
            self.assertTrue(d3["is_correct"])
            self.assertEqual(d3["understanding_score"], 90)
            self.assertEqual(d3["concept_status"], "practicing")
            self.assertEqual(d3["current_concept"], "Network Devices by Layer")

            # 5. Submit 2nd consecutive strong answer -> mastered & transitions to OSI Layers!
            r4 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "switches use MAC at layer 2, routers IP at layer 3"})
            self.assertEqual(r4.status_code, 200)
            d4 = r4.json()
            self.assertEqual(d4["evaluated_concept"], "Network Devices by Layer")
            self.assertEqual(d4["concept_status"], "mastered")
            self.assertEqual(d4["next_concept"], "OSI Layers")
            self.assertEqual(d4["current_concept"], "OSI Layers")
            self.assertTrue(d4["next_question"])
            self.assertIn("mastered", d4["tutor_message"].lower())

            # 6. Check progress retention
            prog = self.client.get(f"/api/tutor/progress/{sid}")
            self.assertEqual(prog.status_code, 200)
            self.assertEqual(prog.json()["current_concept"], "OSI Layers")
            self.assertEqual(prog.json()["concept_progress"]["Network Devices by Layer"]["status"], "mastered")

            # 7. Master the 2nd concept (2 consecutive passes) -> session completes & report generated
            r5 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "7 layers from physical to application"})
            self.assertEqual(r5.status_code, 200)
            self.assertEqual(r5.json()["status"], "active")

            r6 = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "transport layer handles end to end delivery"})
            self.assertEqual(r6.status_code, 200)
            d6 = r6.json()
            self.assertEqual(d6["status"], "completed")
            self.assertIsNone(d6["next_question"])
            self.assertIsNotNone(d6["report"])
            self.assertTrue(d6["report"]["completed"])
            self.assertEqual(d6["report"]["mastered_count"], 2)

            # 8. Fetch final report endpoint
            rep = self.client.get(f"/api/tutor/report/{sid}")
            self.assertEqual(rep.status_code, 200)
            rep_data = rep.json()
            self.assertTrue(rep_data["completed"])
            self.assertEqual(rep_data["topic"], "osi_001")
            self.assertGreater(rep_data["average_improvement"], 0)

            # 9. Submitting answer after completion returns 400
            r_after = self.client.post("/api/tutor/answer", json={"session_id": sid, "student_answer": "extra"})
            self.assertEqual(r_after.status_code, 400)

    def test_independent_topic_sessions_and_shared_context(self):
        with (
            patch.object(tutor_agent, "client", self.fake_client),
            patch.object(evaluator, "client", self.fake_client),
            patch.object(question_generator, "client", self.fake_client),
        ):
            topics_resp = self.client.get("/api/tutor/topics")
            self.assertEqual(topics_resp.status_code, 200)
            self.assertGreaterEqual(len(topics_resp.json()["topics"]), 3)

            s_tcp = self.client.post("/api/tutor/start", json={"topic_id": "tcp_001"}).json()
            s_ip = self.client.post("/api/tutor/start", json={"topic_id": "ip_001"}).json()

            self.assertNotEqual(s_tcp["session_id"], s_ip["session_id"])
            self.assertEqual(s_tcp["topic_id"], "tcp_001")
            self.assertEqual(s_ip["topic_id"], "ip_001")
            # Shared bulk context appears in retrieved study context for both sessions
            tcp_session = sessions[s_tcp["session_id"]]
            ip_session = sessions[s_ip["session_id"]]
            self.assertIn("Shared Bulk Document Context", tcp_session["study_context"])
            self.assertIn("Shared Bulk Document Context", ip_session["study_context"])

    def test_default_empty_start_chat_alias_and_not_found(self):
        with (
            patch.object(tutor_agent, "client", self.fake_client),
            patch.object(evaluator, "client", self.fake_client),
            patch.object(question_generator, "client", self.fake_client),
        ):
            start_resp = self.client.post("/api/tutor/start")
            self.assertEqual(start_resp.status_code, 200)
            data = start_resp.json()
            self.assertEqual(data["topic_id"], "tcp_001")
            self.assertEqual(data["concept"], "Three-Way Handshake")
            self.assertEqual(
                data["weak_concepts"],
                ["Three-Way Handshake", "Flow Control", "Congestion Control", "TCP vs UDP"],
            )

            # Verify default tcp_001 quiz has 10 questions with 5 wrong answers
            tcp_quiz = main.get_quiz_results_for_topic("tcp_001")
            self.assertEqual(len(tcp_quiz["questions"]), 10)
            self.assertEqual(sum(1 for q in tcp_quiz["questions"] if not q["is_correct"]), 5)

            chat_resp = self.client.post(
                "/api/tutor/chat",
                json={"session_id": data["session_id"], "message": "SYN, SYN-ACK, ACK"},
            )
            self.assertEqual(chat_resp.status_code, 200)
            self.assertTrue(chat_resp.json()["is_correct"])

            self.assertEqual(self.client.get("/api/tutor/report/missing-id").status_code, 404)
            self.assertEqual(
                self.client.post(
                    "/api/tutor/answer",
                    json={"session_id": "missing-id", "student_answer": "test"},
                ).status_code,
                404,
            )


if __name__ == "__main__":
    unittest.main()
