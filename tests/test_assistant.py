"""Тесты умного ассистента против mock_gemini_server (без настоящего ключа).

    python -m unittest discover tests
"""

import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import assistant_ai_final as ai  # noqa: E402
import mock_gemini_server as mock  # noqa: E402

PORT = 8799


class AssistantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.argv.append("-q")
        cls.server = mock.make_server(PORT)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        ai.API_BASE = f"http://localhost:{PORT}"
        ai.API_KEY = "TEST_KEY"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.profile = os.path.join(self.tmp.name, "user.json")
        ai.TRIM_MODE = "count"
        ai.MAX_HISTORY = 10
        ai.MAX_CHARS = 1500

    def tearDown(self):
        self.tmp.cleanup()

    # --- обрезка ---------------------------------------------------------
    def test_trim_by_count_starts_with_user(self):
        h = [ai.make_message("user" if i % 2 == 0 else "model", str(i)) for i in range(7)]
        ai.trim_by_count(h, 4)
        self.assertEqual(h[0]["role"], "user")
        self.assertLessEqual(len(h), 4)

    def test_trim_by_chars_removes_pairs(self):
        h = []
        for i in range(5):
            h.append(ai.make_message("user", "u" * 200))
            h.append(ai.make_message("model", "m" * 200))
        h.append(ai.make_message("user", "последний вопрос"))
        ai.trim_by_chars(h, 1000)
        self.assertLessEqual(ai.total_chars(h), 1000)
        self.assertEqual(h[0]["role"], "user")
        self.assertEqual(len(h) % 2, 1)
        self.assertEqual(ai.message_text(h[-1]), "последний вопрос")

    # --- запросы ---------------------------------------------------------
    def test_failed_request_removes_user_message(self):
        bot = ai.Assistant(self.profile)
        bot.reply("привет")
        answer = bot.reply("сломайся #fail500")
        self.assertTrue(answer.startswith("[Ошибка]"))
        self.assertEqual(len(bot.history), 2)
        bot.reply("ещё раз привет")   # без 400 — роли не сломались
        self.assertEqual([m["role"] for m in bot.history], ["user", "model"] * 2)

    def test_context_kept(self):
        bot = ai.Assistant(self.profile)
        bot.reply("Мой любимый цвет — зелёный")
        self.assertIn("зелёный", bot.reply("Какой мой любимый цвет?"))

    def test_memory_limit_4_forgets(self):
        ai.MAX_HISTORY = 4
        bot = ai.Assistant(self.profile)
        bot.reply("Мой любимый цвет — синий")
        for i in range(5):
            bot.reply(f"другая тема {i}")
        self.assertNotIn("синий", bot.reply("Какой мой любимый цвет?"))

    def test_summary_does_not_change_history(self):
        bot = ai.Assistant(self.profile)
        bot.reply("привет")
        before = list(bot.history)
        self.assertTrue(bot.reply("подведи итог разговора").startswith("Итог:"))
        self.assertEqual(bot.history, before)

    # --- команды и профиль ----------------------------------------------
    def test_persona_switch(self):
        bot = ai.Assistant(self.profile)
        bot.reply("персона пират")
        self.assertIn("Йо-хо-хо", bot.reply("как дела"))

    def test_nick_and_forget(self):
        with open(self.profile, "w", encoding="utf-8") as f:
            json.dump({"nickname": "Хикал", "city": "Астана"}, f, ensure_ascii=False)
        bot = ai.Assistant(self.profile)
        self.assertIn("Пользователя зовут Хикал", bot.system_text)
        bot.reply("забудь ник")
        self.assertNotIn("Хикал", bot.system_text)
        with open(self.profile, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data, {"city": "Астана"})

    def test_clear_memory(self):
        bot = ai.Assistant(self.profile)
        bot.reply("привет")
        bot.reply("очисти память")
        self.assertEqual(bot.history, [])


if __name__ == "__main__":
    unittest.main()
