import os
import tempfile
import unittest

from app.flashcards import Flashcard, FlashcardGenerator
from app.memory import MemoryStore, ProgressMemory
from app.planner import StudyPlanner
from app.quiz_generator import MCQ, Quiz, QuizGenerator
from app.retriever import Retriever, chunk_text


class FakeLLM:
    def __init__(self, response: str) -> None:
        self.response = response

    def generate(self, prompt: str) -> str:
        return self.response


class RetrieverTests(unittest.TestCase):
    def test_chunk_and_reset(self) -> None:
        retriever = Retriever()
        chunks = chunk_text("Alpha beta gamma. " * 100, size=120, overlap=20)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(retriever.add_document("Alpha beta gamma"), 1)
        self.assertFalse(retriever.is_empty)
        retriever.reset()
        self.assertTrue(retriever.is_empty)
        self.assertEqual(retriever.full_text(), "")


class QuizTests(unittest.TestCase):
    def test_grade_tracks_topic_results(self) -> None:
        quiz = Quiz(
            questions=[
                MCQ("Q1", {"A": "Yes", "B": "No", "C": "Maybe", "D": "Unknown"}, "A", "A is correct", "Arrays"),
                MCQ("Q2", {"A": "Yes", "B": "No", "C": "Maybe", "D": "Unknown"}, "B", "B is correct", "Arrays"),
            ]
        )
        result = QuizGenerator.grade(quiz, {0: "A", 1: "A"})
        self.assertEqual(result["score"], 1)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["per_topic"]["Arrays"], [True, False])

    def test_generate_quiz_repairs_json_fences(self) -> None:
        response = '''```json
        {"questions":[{"question":"What is 2+2?","options":{"A":"3","B":"4","C":"5","D":"6"},"answer":"B","explanation":"2+2=4","topic":"Math"}]}
        ```'''
        quiz = QuizGenerator(FakeLLM(response)).generate_quiz("Basic arithmetic", n=1)
        self.assertEqual(len(quiz), 1)
        self.assertTrue(quiz.questions[0].is_correct("B"))


class MemoryTests(unittest.TestCase):
    def test_progress_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "memory.json")
            store = MemoryStore(path)
            store.progress.record_quiz("Neural Networks", True)
            store.progress.record_quiz("Neural Networks", False)
            store.save()

            restored = MemoryStore(path)
            data = restored.progress.as_dict()["Neural Networks"]
            self.assertEqual(data["attempts"], 2)
            self.assertEqual(data["correct"], 1)


class FlashcardTests(unittest.TestCase):
    def test_review_reschedules_card(self) -> None:
        card = Flashcard("Front", "Back")
        card.review(5)
        self.assertEqual(card.reps, 1)
        self.assertEqual(card.interval_days, 1.0)
        card.review(5)
        self.assertEqual(card.reps, 2)
        self.assertEqual(card.interval_days, 6.0)


class PlannerTests(unittest.TestCase):
    def test_hours_per_week_is_passed_to_prompt(self) -> None:
        llm = FakeLLM('{"weeks":[{"week":1,"theme":"Review","tasks":["Practice"],"self_test":"Quiz"}]}')
        captured = []

        class CapturingLLM:
            def generate(self, prompt: str) -> str:
                captured.append(prompt)
                return llm.generate(prompt)

        planner = StudyPlanner(CapturingLLM())
        planner.build_plan(["Algebra"], ProgressMemory(), weeks=1, hours_per_week=12)
        self.assertIn("~12 study hours per week", captured[0])


if __name__ == "__main__":
    unittest.main()
