"""
Учебный mock-сервер, имитирующий Gemini API (generateContent).

Нужен для локального тестирования без настоящего ключа:
    python mock_gemini_server.py
    GEMINI_API_BASE=http://localhost:8765
    GEMINI_API_KEY=TEST_KEY

Что умеет:
* проверяет ключ (?key=TEST_KEY или заголовок x-goog-api-key), иначе 403;
* как настоящий API, возвращает 400, если роли в contents не чередуются
  или первое сообщение не от "user";
* «помнит» только то, что пришло в contents (stateless), поэтому на нём
  хорошо видно, как работает обрезка истории;
* учитывает systemInstruction (стиль персоны и имя пользователя);
* слово #fail500 в сообщении вызывает ошибку 500 — для проверки
  удаления последней реплики пользователя при сбое.
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HOST = "localhost"
PORT = 8765
VALID_KEY = "TEST_KEY"

FACT_RE = re.compile(r"мой любим\w*\s+(\w+)\s*(?:—|-|–|:|это)?\s*([\w-]+)", re.IGNORECASE)
QUESTION_RE = re.compile(r"как\w*\s+мой\s+любим\w*\s+(\w+)", re.IGNORECASE)


def text_of(message):
    return " ".join(p.get("text", "") for p in message.get("parts", []))


def validate(contents):
    if not isinstance(contents, list) or not contents:
        return "contents must be a non-empty list"
    if contents[0].get("role") != "user":
        return "Please ensure that multiturn requests start with a user turn."
    for prev, cur in zip(contents, contents[1:]):
        if prev.get("role") == cur.get("role"):
            return "Please ensure that multiturn requests alternate between user and model."
    for m in contents:
        if m.get("role") not in ("user", "model"):
            return f"Invalid role: {m.get('role')}"
    return None


def style_prefix(system_text):
    s = system_text.lower()
    if "пират" in s:
        return "Йо-хо-хо, юнга! "
    if "тренер" in s:
        return "Давай, чемпион! "
    if "библиотекар" in s:
        return "Тише, читатель. "
    if "друг" in s:
        return "Слушай, дружище, "
    return ""


def make_reply(contents, system_text):
    last = text_of(contents[-1])
    low = last.lower()
    prefix = style_prefix(system_text)

    name_match = re.search(r"Пользователя зовут ([^.\n]+)", system_text)
    if name_match:
        prefix += f"{name_match.group(1).strip()}, "

    if low.startswith("подведи итог") or "краткий итог" in low:
        user_lines = low.count("пользователь:")
        return (f"{prefix}в разговоре было сообщений пользователя: {user_lines}. "
                "Обсуждали темы из переданной истории.")

    q = QUESTION_RE.search(last)
    if q:
        thing = q.group(1).lower()
        for m in contents[:-1]:
            if m.get("role") != "user":
                continue
            for f in FACT_RE.finditer(text_of(m)):
                if f.group(1).lower().startswith(thing[:4]):
                    return f"{prefix}Твой любимый {thing} — {f.group(2)}."
        return f"{prefix}Не знаю: в истории, которую мне передали, об этом ничего нет."

    if "как меня зовут" in low:
        if name_match:
            return f"{style_prefix(system_text)}Тебя зовут {name_match.group(1).strip()}."
        return f"{prefix}Я не знаю, как тебя зовут."

    return f"{prefix}Понял тебя (в контексте {len(contents)} сообщ.). Ты сказал: «{last[:80]}»."


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code, message, status):
        self._send(code, {"error": {"code": code, "message": message, "status": status}})

    def do_POST(self):
        url = urlparse(self.path)
        if not url.path.endswith(":generateContent"):
            return self._error(404, "Not found", "NOT_FOUND")
        key = parse_qs(url.query).get("key", [None])[0] or self.headers.get("x-goog-api-key")
        if key != VALID_KEY:
            return self._error(403, "API key not valid.", "PERMISSION_DENIED")
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._error(400, "Invalid JSON payload", "INVALID_ARGUMENT")

        contents = data.get("contents")
        problem = validate(contents)
        if problem:
            return self._error(400, problem, "INVALID_ARGUMENT")
        if "#fail500" in text_of(contents[-1]):
            return self._error(500, "Internal error (simulated)", "INTERNAL")

        system_text = text_of(data.get("systemInstruction") or {})
        reply = make_reply(contents, system_text)
        self._send(200, {
            "candidates": [{
                "content": {"role": "model", "parts": [{"text": reply}]},
                "finishReason": "STOP",
            }],
            "modelVersion": "mock-gemini",
        })

    def log_message(self, fmt, *args):
        if "-q" not in sys.argv:
            sys.stderr.write("[mock] " + fmt % args + "\n")


def make_server(port=PORT):
    return ThreadingHTTPServer((HOST, port), Handler)


if __name__ == "__main__":
    server = make_server()
    print(f"Mock Gemini API: http://{HOST}:{PORT}  (ключ: {VALID_KEY}). Ctrl+C — стоп.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
