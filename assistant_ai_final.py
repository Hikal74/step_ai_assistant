"""
Умный ассистент на Gemini API (ДЗ №5, все три уровня).

* Уровень 1 — своя персона «библиотекарь» в словаре PERSONAS.
* Уровень 2 — команда «подведи итог разговора» (отдельный запрос к модели).
* Уровень 3 — ник из user.json в systemInstruction, команда «забудь ник»,
  обрезка памяти по символам (парами user + model).

Запуск:
    python assistant_ai_final.py
Ключ и адрес берутся из .env (см. .env.example). Для тренировки без ключа:
    python mock_gemini_server.py
    GEMINI_API_BASE=http://localhost:8765  GEMINI_API_KEY=TEST_KEY
"""

import json
import os

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv не обязателен
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

API_KEY = os.getenv("GEMINI_API_KEY", "")
API_BASE = os.getenv("GEMINI_API_BASE", "https://generativelanguage.googleapis.com").rstrip("/")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
TIMEOUT = 30

# --- Настройки памяти ---------------------------------------------------
# TRIM_MODE = "count" — по количеству сообщений (MAX_HISTORY), уровни 1–2;
# TRIM_MODE = "chars" — по сумме символов (MAX_CHARS), уровень 3.
TRIM_MODE = os.getenv("TRIM_MODE", "chars")
MAX_HISTORY = int(os.getenv("MAX_HISTORY", "10"))
MAX_CHARS = int(os.getenv("MAX_CHARS", "1500"))

USER_FILE = os.path.join(BASE_DIR, "user.json")

# --- Персоны (формула: Роль — Задача — Контекст — Стиль — Формат) --------
PERSONAS = {
    "друг": (
        "Ты — дружелюбный собеседник и хороший друг. Общайся свободно и "
        "поддерживай пользователя. Давай краткие советы — не длиннее 3 предложений."
    ),
    "тренер": (
        "Ты — энергичный спортивный тренер. Мотивируй пользователя, используй "
        "спортивные аналогии и короткие мотивирующие фразы. Никакой грубости. "
        "Отвечай не длиннее 3 предложений."
    ),
    "пират": (
        "Ты — старый пират. Используй морской сленг и обращайся к пользователю "
        "как к юнге. Отвечай коротко, 1–2 предложения."
    ),
    # Уровень 1: собственная персона
    "библиотекарь": (
        "Ты — спокойный школьный библиотекарь, который любит книги и точные "
        "факты. Отвечай вежливо и по делу, а к ответу добавляй одну подходящую "
        "книгу для чтения. Не больше 3 предложений, без сленга."
    ),
}
DEFAULT_PERSONA = "друг"

HELP_TEXT = """Команды:
  персоны                  — список персон
  персона <имя>            — сменить персону
  сколько ты помнишь       — размер памяти
  очисти память            — стереть историю
  подведи итог разговора   — краткое резюме беседы
  мой ник <ник>            — сохранить ник в user.json
  забудь ник               — удалить ник из профиля и инструкции
  помощь                   — эта справка
  выход                    — завершить"""


# ======================= Профиль пользователя (ур. 3) ====================

def load_profile(path=None):
    path = path or USER_FILE
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        print("[!] Не удалось прочитать профиль, работаю без него.")
        return {}


def save_profile(profile, path=None):
    path = path or USER_FILE
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)


def get_nick(profile):
    for key in ("nickname", "nick", "name"):
        value = profile.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def forget_nick(path=None):
    """Удаляет ник из файла профиля. Возвращает True, если что-то удалено."""
    profile = load_profile(path)
    removed = False
    for key in ("nickname", "nick", "name"):
        if key in profile:
            del profile[key]
            removed = True
    if removed:
        save_profile(profile, path)
    return removed


def build_system_instruction(persona, nick=None):
    text = PERSONAS.get(persona, PERSONAS[DEFAULT_PERSONA])
    if nick:
        text += f" Пользователя зовут {nick}."
    return text


# ======================= Работа с историей ================================

def make_message(role, text):
    return {"role": role, "parts": [{"text": text}]}


def message_text(message):
    return "".join(p.get("text", "") for p in message.get("parts", []))


def plural(n, one, few, many):
    """plural(5, "сообщение", "сообщения", "сообщений") -> "сообщений"."""
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def ensure_starts_with_user(history):
    """После обрезки диалог должен начинаться с "user", иначе — ошибка 400."""
    while history and history[0]["role"] != "user":
        del history[0]


def trim_by_count(history, max_history=None):
    max_history = max_history or MAX_HISTORY
    history[:] = history[-max_history:]
    ensure_starts_with_user(history)


def total_chars(history):
    return sum(len(message_text(m)) for m in history)


def trim_by_chars(history, max_chars=None):
    """Удаляет самые старые сообщения парами (user + model), пока сумма
    символов больше лимита. Последнюю реплику пользователя не трогаем."""
    max_chars = max_chars or MAX_CHARS
    ensure_starts_with_user(history)
    while total_chars(history) > max_chars and len(history) > 2:
        del history[0:2]
        ensure_starts_with_user(history)


def trim_history(history):
    if TRIM_MODE == "chars":
        trim_by_chars(history)
    else:
        trim_by_count(history)


# ======================= Запрос к API =====================================

def build_body(history, system_text):
    return {
        "systemInstruction": {"parts": [{"text": system_text}]},
        "contents": history,
    }


def call_gemini(history, system_text):
    """Возвращает (True, текст ответа) или (False, описание ошибки)."""
    if not API_KEY:
        return False, "не задан GEMINI_API_KEY (см. .env.example)"
    url = f"{API_BASE}/v1beta/models/{MODEL}:generateContent"
    try:
        resp = requests.post(
            url,
            headers={"x-goog-api-key": API_KEY, "Content-Type": "application/json"},
            json=build_body(history, system_text),
            timeout=TIMEOUT,
        )
    except requests.RequestException as e:
        return False, f"нет связи с сервером ({e.__class__.__name__})"

    if resp.status_code != 200:
        try:
            msg = resp.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            msg = resp.text[:200]
        return False, f"сервер вернул {resp.status_code}: {msg}"

    try:
        parts = resp.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except (ValueError, KeyError, IndexError, TypeError):
        return False, "непонятный формат ответа"
    if not text:
        return False, "пустой ответ модели"
    return True, text


def ask(history, user_text, system_text):
    """Полный цикл одной реплики по алгоритму из п. 2.2."""
    history.append(make_message("user", user_text))   # 1. добавление
    trim_history(history)                              # 2–3. обрезка + проверка
    ok, answer = call_gemini(history, system_text)
    if not ok:
        history.pop()                                  # 4. удаление при сбое
        return False, answer
    history.append(make_message("model", answer))      # 5. ответ модели
    return True, answer


def summarize(history, system_text):
    """Уровень 2: отдельный запрос с просьбой подытожить историю.
    Сам список history при этом не меняется."""
    if not history:
        return False, "Пока нечего подытоживать — история пуста."
    lines = []
    for m in history:
        who = "Пользователь" if m["role"] == "user" else "Ассистент"
        lines.append(f"{who}: {message_text(m)}")
    prompt = ("Подведи итог разговора в 2–3 предложениях: о чём говорили и "
              "какие факты о пользователе прозвучали.\n\n" + "\n".join(lines))
    return call_gemini([make_message("user", prompt)], system_text)


# ======================= Служебные команды ================================

class Assistant:
    def __init__(self, profile_path=None):
        self.profile_path = profile_path or USER_FILE
        self.history = []
        self.persona = DEFAULT_PERSONA
        self.nick = get_nick(load_profile(self.profile_path))

    @property
    def system_text(self):
        return build_system_instruction(self.persona, self.nick)

    def handle_command(self, text):
        """Возвращает строку-ответ, если это служебная команда, иначе None.
        Команды обрабатываются в Python и не тратят токены."""
        low = text.lower().strip().rstrip(".!?")

        if low in ("помощь", "help"):
            return HELP_TEXT
        if low == "очисти память":
            self.history.clear()
            return "Память очищена."
        if low == "персоны":
            return "Доступные персоны: " + ", ".join(PERSONAS)
        if low.startswith("персона "):
            name = low.split(" ", 1)[1].strip()
            if name not in PERSONAS:
                return f"Нет такой персоны. Доступны: {', '.join(PERSONAS)}"
            self.persona = name
            return f"Персона переключена: {name}."
        if low == "сколько ты помнишь":
            if TRIM_MODE == "chars":
                n = len(self.history)
                return (f"Помню {n} {plural(n, 'сообщение', 'сообщения', 'сообщений')}, "
                        f"{total_chars(self.history)} из {MAX_CHARS} символов.")
            return f"Помню {len(self.history)} из {MAX_HISTORY} сообщений."
        if low == "подведи итог разговора":
            ok, result = summarize(self.history, self.system_text)
            return ("Итог: " + result) if ok else f"[Ошибка] {result}"
        if low.startswith("мой ник "):
            nick = text.strip()[len("мой ник "):].strip()
            profile = load_profile(self.profile_path)
            profile["nickname"] = nick
            save_profile(profile, self.profile_path)
            self.nick = nick
            return f"Запомнил ник: {nick}."
        if low == "забудь ник":
            removed = forget_nick(self.profile_path)
            self.nick = None
            return "Ник удалён из профиля и инструкции." if removed else "Ник и так не сохранён."
        return None

    def reply(self, text):
        answer = self.handle_command(text)
        if answer is not None:
            return answer
        ok, answer = ask(self.history, text, self.system_text)
        return answer if ok else f"[Ошибка] {answer}. Сообщение не сохранено, попробуй ещё раз."


def main():
    bot = Assistant()
    print("Умный ассистент на Gemini. Напиши «помощь» для списка команд.")
    print(f"Персона: {bot.persona}. Режим памяти: {TRIM_MODE}.")
    if bot.nick:
        print(f"Профиль загружен, ник: {bot.nick}")
    while True:
        try:
            text = input("\nТы: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nПока!")
            break
        if not text:
            continue
        if text.lower() in ("выход", "пока", "exit", "quit"):
            print("Ассистент: До встречи!")
            break
        print("Ассистент:", bot.reply(text))


if __name__ == "__main__":
    main()
