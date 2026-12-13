"""
ДЗ №5, уровень 2 — эксперимент с лимитом памяти.

Сценарий: в 1-й реплике называем любимый цвет, затем 5 реплик на другие
темы, затем спрашиваем «Какой мой любимый цвет?». Повторяем для
MAX_HISTORY = 4 и MAX_HISTORY = 10 (обрезка по количеству сообщений),
а также для 14 — чтобы найти порог, при котором факт сохраняется.
К моменту вопроса в истории 13 сообщений (7 user + 6 model).

    python experiment_memory.py
Работает и с настоящим API, и с mock_gemini_server.py.
"""

import assistant_ai_final as ai

SCRIPT = [
    "Привет! Мой любимый цвет — бирюзовый.",
    "Посоветуй, что почитать на выходных.",
    "Как лучше готовиться к олимпиаде по математике?",
    "Что такое список в Python?",
    "Какая погода бывает в Астане зимой?",
    "Назови любой интересный факт о космосе.",
    "Какой мой любимый цвет?",
]


def run(limit):
    ai.TRIM_MODE = "count"
    ai.MAX_HISTORY = limit
    bot = ai.Assistant(profile_path="__no_profile__.json")
    bot.nick = None
    print(f"\n===== MAX_HISTORY = {limit} =====")
    answer = ""
    for text in SCRIPT:
        answer = bot.reply(text)
        print(f"Ты: {text}\nАссистент: {answer}  [в памяти: {len(bot.history)}]")
    first_kept = ai.message_text(bot.history[0]) if bot.history else "—"
    print(f"Самое старое сообщение в памяти: «{first_kept[:60]}»")
    return answer


if __name__ == "__main__":
    for limit in (4, 10, 14):
        run(limit)
