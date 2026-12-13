"""Тесты логики голосового ассистента без микрофона и интернета."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import voice_assistant_final as va  # noqa: E402


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        va.LOG_FILE = os.path.join(self.tmp.name, "log_speech.txt")
        va.NOTES_FILE = os.path.join(self.tmp.name, "notes.txt")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_reactions(self):
        self.assertIn("Пожалуйста", va.react("Спасибо большое"))
        self.assertIn("музык", va.react("включи музыку").lower())
        self.assertIn("прогноз", va.react("какая сегодня погода"))

    def test_poka_not_in_pokazhi(self):
        self.assertNotEqual(va.react("покажи время"), va.STOP)
        self.assertEqual(va.react("пока"), va.STOP)

    def test_wake_word_variants(self):
        for phrase in ("Аида, привет", "айда который час", "аиде спасибо"):
            self.assertTrue(va.has_wake_word(phrase), phrase)
        self.assertFalse(va.has_wake_word("привет как дела"))
        self.assertEqual(va.strip_wake_word("Аида, привет"), "привет")

    def test_wake_word_gate_and_log(self):
        a = va.VoiceAssistant(use_wake_word=True)
        a.handle("привет")                       # без активации — не логируется
        self.assertFalse(os.path.exists(va.LOG_FILE))
        a.handle("Аида привет")
        with open(va.LOG_FILE, encoding="utf-8") as f:
            self.assertIn("Привет! Я Аида", f.read())

    def test_wake_word_then_command(self):
        a = va.VoiceAssistant(use_wake_word=True)
        a.handle("Аида")
        self.assertTrue(a.awaiting_command)
        a.handle("спасибо")
        with open(va.LOG_FILE, encoding="utf-8") as f:
            self.assertIn("Пожалуйста", f.read())

    def test_notes(self):
        self.assertEqual(va.react("прочитай заметки"), "Заметок пока нет.")
        va.react("запиши купить хлеб")
        va.react("Запиши: сделать домашку")
        notes = va.react("прочитай заметки")
        self.assertIn("купить хлеб", notes)
        self.assertIn("сделать домашку", notes)
        self.assertRegex(notes, r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\]")

    def test_report_csv(self):
        path = os.path.join(self.tmp.name, "report.csv")
        a = va.VoiceAssistant(use_wake_word=True, report_path=path)
        a.handle("Аида привет", "f1.wav")
        a.handle("привет", "f2.wav")
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[1], "f1.wav;Аида привет;да")
        self.assertEqual(lines[2], "f2.wav;привет;нет")


if __name__ == "__main__":
    unittest.main()
