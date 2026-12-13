"""
Голосовой ассистент «Аида» (ДЗ №6, все три уровня).

* Уровень 1 — новые реакции в react(): «спасибо», «музык», «погода» (+ «шутк»),
  журнал log_speech.txt.
* Уровень 2 — слово активации «аида» (и вариации, например «айда»),
  вывод всех гипотез распознавания (--show-all), отчёт для таблицы (--report).
* Уровень 3 — голосовые заметки: «запиши ...» и «прочитай заметки» (notes.txt).

Запуск:
    python voice_assistant_final.py                      # микрофон
    python voice_assistant_final.py audio/privit.wav ... # аудиофайлы (fallback)
    python voice_assistant_final.py --text               # ввод с клавиатуры (отладка)
Флаги:
    --no-wake     реагировать на всё, без слова активации
    --show-all    печатать все гипотезы recognize_google(show_all=True)
    --report F    дописывать строки «файл; распознано; активация» в CSV-файл F
"""

import argparse
import csv
import glob
import os
import random
import re
import sys
from datetime import datetime

import speech_recognition as sr

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LANGUAGE = "ru-RU"
LOG_FILE = os.path.join(BASE_DIR, "log_speech.txt")
NOTES_FILE = os.path.join(BASE_DIR, "notes.txt")
AUDIO_DIR = os.path.join(BASE_DIR, "audio")

AMBIENT_DURATION = 1      # сек. на замер фонового шума
LISTEN_TIMEOUT = 5        # сек. ожидания начала речи
PHRASE_TIME_LIMIT = 8     # макс. длина одной фразы

# «аида», «аиды», «аиде», «айда», «аидочка» … — частые варианты распознавания имени
WAKE_RE = re.compile(r"\b(?:аид|айд|аит)\w*", re.IGNORECASE)

JOKES = [
    "Почему программисты путают Хэллоуин и Рождество? Потому что Oct 31 = Dec 25.",
    "Мой код работает, и я не знаю почему. Мой код не работает, и я тоже не знаю почему.",
]

STOP = "__stop__"


# ======================= Журнал и заметки =================================

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log_speech(heard, answer):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{now()} | услышано: {heard} | ответ: {answer}\n")


def save_note(text):
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{now()}] {text}\n")


def read_notes():
    if not os.path.exists(NOTES_FILE):
        return ""
    with open(NOTES_FILE, encoding="utf-8") as f:
        return f.read().strip()


# ======================= Слово активации (ур. 2) ==========================

def has_wake_word(text):
    return bool(WAKE_RE.search(text.lower()))


def strip_wake_word(text):
    cleaned = WAKE_RE.sub("", text.lower(), count=1)
    return re.sub(r"^[\s,.!?]+|[\s,]+$", "", cleaned).strip()


# ======================= Реакции ==========================================

def react(text):
    """Возвращает ответ ассистента на распознанную фразу
    (или STOP, если пора завершать)."""
    t = text.lower().strip()

    # --- Уровень 3: заметки (проверяем первыми, чтобы текст заметки
    #     не перехватили другие ключевые слова)
    m = re.search(r"\bзапиши\b[\s,:]*(.*)", t)
    if m:
        note = m.group(1).strip()
        if not note:
            return "Что записать? Скажи «запиши» и текст заметки."
        save_note(note)
        return f"Записала: «{note}»."
    if "прочитай заметки" in t or "прочитай заметку" in t:
        notes = read_notes()
        return "Твои заметки:\n" + notes if notes else "Заметок пока нет."

    # --- Базовые реакции с урока
    if re.search(r"\b(?:пока|стоп|выход)\b", t):   # \b — чтобы «покажи» не считалось «пока»
        return STOP
    if "привет" in t or "здравствуй" in t:
        return "Привет! Я Аида, твой голосовой ассистент."
    if "как дела" in t:
        return "Отлично, спасибо! Готова помогать."
    if "время" in t or "который час" in t:
        return "Сейчас " + datetime.now().strftime("%H:%M") + "."
    if "дата" in t or "число" in t:
        return "Сегодня " + datetime.now().strftime("%d.%m.%Y") + "."

    # --- Уровень 1: новые реакции
    if "спасибо" in t:
        return "Пожалуйста! Обращайся ещё."
    if "музык" in t:
        return "Включила бы тебе музыку, но пока умею только советовать: попробуй lo-fi для учёбы."
    if "погод" in t:
        return "Я пока не подключена к прогнозу. Выгляни в окно или открой приложение погоды."
    if "шутк" in t or "пошути" in t:
        return random.choice(JOKES)

    return "Я пока не знаю такой команды. Скажи «привет», «время» или «запиши ...»."


# ======================= Распознавание ====================================

def recognize(recognizer, audio, show_all=False):
    """Возвращает распознанный текст. Исключения пробрасываются наверх."""
    if not show_all:
        return recognizer.recognize_google(audio, language=LANGUAGE)

    result = recognizer.recognize_google(audio, language=LANGUAGE, show_all=True)
    alternatives = result.get("alternative", []) if isinstance(result, dict) else []
    if not alternatives:
        raise sr.UnknownValueError()
    print("  Гипотезы распознавания:")
    for i, alt in enumerate(alternatives, 1):
        conf = alt.get("confidence")
        conf_text = f" (уверенность {conf:.2f})" if conf is not None else ""
        print(f"    {i}. {alt.get('transcript', '')}{conf_text}")
    return alternatives[0].get("transcript", "")


def listen_microphone(recognizer, microphone):
    with microphone as source:
        recognizer.adjust_for_ambient_noise(source, duration=AMBIENT_DURATION)
        print("\nСлушаю...")
        return recognizer.listen(source, timeout=LISTEN_TIMEOUT,
                                 phrase_time_limit=PHRASE_TIME_LIMIT)


def audio_from_file(recognizer, path):
    with sr.AudioFile(path) as source:
        return recognizer.record(source)


# ======================= Логика диалога ===================================

class VoiceAssistant:
    def __init__(self, use_wake_word=True, report_path=None):
        self.use_wake_word = use_wake_word
        self.report_path = report_path
        self.awaiting_command = False   # после одиночного «Аида» ждём команду

    def write_report(self, source, text, activated):
        if not self.report_path:
            return
        new_file = not os.path.exists(self.report_path)
        with open(self.report_path, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            if new_file:
                w.writerow(["источник", "распознанный текст", "активация"])
            w.writerow([source, text, "да" if activated else "нет"])

    def handle(self, text, source="микрофон"):
        """Обрабатывает распознанный текст. Возвращает False, если пора выйти."""
        print(f"Ты: {text}")
        activated = True
        command = text

        if self.use_wake_word:
            if has_wake_word(text):
                command = strip_wake_word(text)
            elif self.awaiting_command:
                self.awaiting_command = False
            else:
                activated = False

        self.write_report(source, text, activated)

        if not activated:
            print("  (нет слова активации «Аида» — пропускаю)")
            return True

        if not command:
            self.awaiting_command = True
            answer = "Слушаю!"
        else:
            self.awaiting_command = False
            answer = react(command)

        if answer == STOP:
            answer = "До встречи!"
            print(f"Аида: {answer}")
            log_speech(text, answer)
            return False

        print(f"Аида: {answer}")
        log_speech(text, answer)
        return True


def process_audio(assistant, recognizer, audio, show_all, source):
    try:
        text = recognize(recognizer, audio, show_all)
    except sr.UnknownValueError:
        print("Не удалось распознать речь.")
        return True
    except sr.RequestError as e:
        print(f"Проблема со связью с сервером распознавания: {e}")
        return True
    return assistant.handle(text, source)


def run_files(assistant, files, show_all):
    recognizer = sr.Recognizer()
    for path in files:
        print(f"\n--- Файл: {path}")
        try:
            audio = audio_from_file(recognizer, path)
        except (OSError, ValueError, EOFError) as e:
            print(f"Не удалось открыть файл: {e}")
            continue
        if not process_audio(assistant, recognizer, audio, show_all, os.path.basename(path)):
            break


def run_microphone(assistant, show_all):
    recognizer = sr.Recognizer()
    microphone = sr.Microphone()   # AttributeError/OSError, если нет PyAudio
    print("Говори! Чтобы выйти, скажи «Аида, пока». Ctrl+C — аварийный выход.")
    while True:
        try:
            audio = listen_microphone(recognizer, microphone)
        except sr.WaitTimeoutError:
            continue                # никто не заговорил — следующая итерация
        if not process_audio(assistant, recognizer, audio, show_all, "микрофон"):
            break


def run_text(assistant):
    print("Текстовый режим (без распознавания). Пустая строка или Ctrl+D — выход.")
    while True:
        try:
            text = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text or not assistant.handle(text, "клавиатура"):
            break


def main(argv=None):
    p = argparse.ArgumentParser(description="Голосовой ассистент «Аида»")
    p.add_argument("files", nargs="*", help="WAV-файлы для распознавания")
    p.add_argument("--no-wake", action="store_true", help="не требовать слово активации")
    p.add_argument("--show-all", action="store_true", help="показывать все гипотезы")
    p.add_argument("--report", help="CSV-файл для таблицы тестов активации")
    p.add_argument("--text", action="store_true", help="ввод с клавиатуры")
    args = p.parse_args(argv)

    assistant = VoiceAssistant(use_wake_word=not args.no_wake, report_path=args.report)
    if assistant.use_wake_word:
        print("Слово активации: «Аида» (отключить: --no-wake).")

    try:
        if args.text:
            run_text(assistant)
        elif args.files:
            run_files(assistant, args.files, args.show_all)
        else:
            try:
                run_microphone(assistant, args.show_all)
            except (AttributeError, OSError, ImportError) as e:
                files = sorted(glob.glob(os.path.join(AUDIO_DIR, "*.wav")))
                print(f"Микрофон недоступен ({e}).")
                if not files:
                    print("В папке audio/ нет WAV-файлов. Запиши их или используй --text.")
                    return 1
                print(f"Переключаюсь на файлы из audio/: {len(files)} шт.")
                run_files(assistant, files, args.show_all)
    except KeyboardInterrupt:
        print("\nОстановлено.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
