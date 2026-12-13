"""Проверка микрофона: есть ли PyAudio и какие устройства видит система."""

import speech_recognition as sr


def main():
    try:
        names = sr.Microphone.list_microphone_names()
    except (AttributeError, OSError, ImportError) as e:
        print(f"PyAudio недоступен: {e}")
        print("Используй режим аудиофайлов: python voice_assistant_final.py audio/privit.wav")
        return

    if not names:
        print("Микрофоны не найдены. Используй режим аудиофайлов (папка audio/).")
        return

    print("Найденные устройства:")
    for i, name in enumerate(names):
        print(f"  [{i}] {name}")

    try:
        with sr.Microphone() as source:
            r = sr.Recognizer()
            r.adjust_for_ambient_noise(source, duration=1)
            print(f"\nМикрофон работает. Порог шума energy_threshold = {r.energy_threshold:.0f}")
    except (OSError, AttributeError) as e:
        print(f"\nНе удалось открыть микрофон по умолчанию: {e}")
        print("Проверь разрешения на микрофон для IDE в настройках ОС.")


if __name__ == "__main__":
    main()
