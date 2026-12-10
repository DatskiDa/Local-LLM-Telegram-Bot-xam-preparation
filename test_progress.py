import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import requests

from checker import VerificationUnavailable, check_answer, send_to_ollama
from progress import ProgressStore


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "progress.sqlite3"
        self.store = ProgressStore(self.path)

    def test_pending_answer_survives_restart_without_reducing_grade(self):
        session = self.store.start(10, 11, [42, 43])
        self.assertTrue(self.store.queue_answer(session, "мой ответ"))
        restarted = ProgressStore(self.path)
        pending = restarted.active(10, 11)
        self.assertEqual((pending.position, pending.pending_answer), (0, "мой ответ"))
        self.assertEqual(restarted.score(session.id), (0, 0))
        self.assertEqual(restarted.mistakes(11), [])
        self.assertFalse(restarted.queue_answer(pending, "другой ответ"))
        self.assertTrue(restarted.grade(pending, 11, 42, True))
        self.assertFalse(restarted.grade(session, 11, 42, False))
        self.assertEqual(restarted.score(session.id), (1, 1))
        self.assertEqual(restarted.active(10, 11).position, 1)

    def test_review_uses_latest_graded_attempt_for_each_user(self):
        first = self.store.start(10, 11, [42, 43])
        self.store.queue_answer(first, "ошибка")
        self.store.grade(first, 11, 42, False)
        self.store.queue_answer(first, "ошибка")
        self.store.grade(first, 11, 43, False)
        self.assertEqual(self.store.mistakes(11), [42, 43])
        self.assertEqual(self.store.mistakes(12), [])
        retry = self.store.start(10, 11, self.store.mistakes(11))
        self.store.queue_answer(retry, "верно")
        self.store.grade(retry, 11, 42, True)
        self.assertEqual(self.store.mistakes(11), [43])
        self.assertEqual(self.store.score(first.id), (0, 2))


class CheckerTests(unittest.TestCase):
    @patch("checker.requests.post", side_effect=requests.Timeout)
    def test_timeout_is_not_an_incorrect_answer(self, post):
        with self.assertRaises(VerificationUnavailable):
            send_to_ollama("вопрос", "эталон", "ответ", {})

    @patch("checker.requests.post")
    def test_response_without_grade_is_retryable(self, post):
        post.return_value = Mock()
        post.return_value.json.return_value = {"message": {"content": "{}"}}
        with self.assertRaises(VerificationUnavailable):
            send_to_ollama("вопрос", "эталон", "ответ", {})

    @patch("checker.requests.post")
    def test_fast_checks_still_work_with_ollama_unreachable(self, post):
        result = check_answer("вопрос", "2", "1", "single_choice", {})
        self.assertFalse(result["is_correct"])
        post.assert_not_called()


class BotFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_keeps_same_answer_and_records_one_grade(self):
        with patch.dict("os.environ", {"BOT_TOKEN": "123456:offline-test"}):
            with patch("progress.ProgressStore"):
                import bot

        with tempfile.TemporaryDirectory() as directory:
            store = ProgressStore(Path(directory) / "progress.sqlite3")
            message = Mock(text="мой ответ")
            message.chat.id = 10
            message.from_user.id = 11
            message.answer = AsyncMock()
            question_id = next(iter(bot.QUESTION_BY_ID))
            session = store.start(10, 11, [question_id])
            with patch.object(bot, "progress", store):
                with patch.object(bot, "check_answer", side_effect=[
                    VerificationUnavailable("offline"),
                    {"is_correct": True, "missing_elements": []},
                ]) as checker:
                    await bot.process_answer(message)
                    self.assertEqual(store.score(session.id), (0, 0))
                    self.assertEqual(store.active(10, 11).pending_answer, "мой ответ")
                    message.text = "/retry"
                    await bot.retry_command(message)
                    self.assertEqual(store.score(session.id), (1, 1))
                    self.assertIsNone(store.active(10, 11))
                    self.assertEqual([call.kwargs["user_answer"] for call in checker.call_args_list],
                                     ["мой ответ", "мой ответ"])


if __name__ == "__main__":
    unittest.main()
