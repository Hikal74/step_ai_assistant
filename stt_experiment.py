"""
ДЗ №6, уровень 3 — эксперимент с качеством распознавания.

Режим «mic»: одна и та же фраза произносится N раз для каждого значения
adjust_for_ambient_noise (по умолчанию 0.5 с и 2.0 с) или для каждого
условия («тихо», «шум»). Скрипт считает процент точных распознаваний.

    python stt_experiment.py mic --phrase "аида который час" --n 10 --durations 0.5 2.0
    python stt_experiment.py mic --phrase "аида который час" --n 10 --conditions тихо шум

Режим «files»: распознаёт заранее записанные WAV-файлы по манифесту
(CSV с колонками file;condition;expected, разделитель «;»).

    python stt_experiment.py files audio/experiment/manifest.csv

Результаты каждой попытки дописываются в stt_results.csv.
"""

import argparse
import csv
import os
import re
import sys
from collections import defaultdict

import speech_recognition as sr

LANGUAGE = "ru-RU"
RESULTS_FILE = "stt_results.csv"


def normalize(text):
    """Сравниваем без регистра, знаков препинания и разницы «ё/е»."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def is_exact(recognized, expected):
    return normalize(recognized) == normalize(expected)


def recognize_safe(recognizer, audio):
    try:
        return recognizer.recognize_google(audio, language=LANGUAGE)
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as e:
        print(f"Нет связи с сервером распознавания: {e}")
        sys.exit(1)


def save_rows(rows):
    new_file = not os.path.exists(RESULTS_FILE)
    with open(RESULTS_FILE, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if new_file:
            w.writerow(["условие", "попытка", "ожидалось", "распознано", "точно"])
        w.writerows(rows)


def print_summary(stats):
    print("\n===== Итог =====")
    print(f"{'Условие':<20}{'Точно':>8}{'Всего':>8}{'Процент':>10}")
    for cond, (ok, total) in stats.items():
        pct = 100 * ok / total if total else 0
        print(f"{cond:<20}{ok:>8}{total:>8}{pct:>9.0f}%")


def run_mic(args):
    recognizer = sr.Recognizer()
    microphone = sr.Microphone()
    if args.conditions:
        plan = [(c, 1.0) for c in args.conditions]
    else:
        plan = [(f"ambient={d}с", d) for d in args.durations]

    stats = {}
    for cond, duration in plan:
        input(f"\nУсловие «{cond}». Подготовь обстановку и нажми Enter...")
        ok = 0
        rows = []
        for i in range(1, args.n + 1):
            with microphone as source:
                recognizer.adjust_for_ambient_noise(source, duration=duration)
                print(f"[{i}/{args.n}] Скажи: «{args.phrase}»")
                try:
                    audio = recognizer.listen(source, timeout=5, phrase_time_limit=8)
                except sr.WaitTimeoutError:
                    print("   тишина — попытка засчитана как ошибка")
                    rows.append([cond, i, args.phrase, "", "нет"])
                    continue
            text = recognize_safe(recognizer, audio)
            exact = is_exact(text, args.phrase)
            ok += exact
            print(f"   распознано: «{text}» — {'точно' if exact else 'ошибка'}")
            rows.append([cond, i, args.phrase, text, "да" if exact else "нет"])
        save_rows(rows)
        stats[cond] = (ok, args.n)
    print_summary(stats)


def run_files(args):
    recognizer = sr.Recognizer()
    base = os.path.dirname(os.path.abspath(args.manifest))
    counters = defaultdict(lambda: [0, 0])
    rows = []
    with open(args.manifest, encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f, delimiter=";"), 1):
            path = os.path.join(base, row["file"])
            with sr.AudioFile(path) as source:
                audio = recognizer.record(source)
            text = recognize_safe(recognizer, audio)
            exact = is_exact(text, row["expected"])
            counters[row["condition"]][0] += exact
            counters[row["condition"]][1] += 1
            print(f"{row['file']}: «{text}» — {'точно' if exact else 'ошибка'}")
            rows.append([row["condition"], i, row["expected"], text, "да" if exact else "нет"])
    save_rows(rows)
    print_summary({k: tuple(v) for k, v in counters.items()})


def main():
    p = argparse.ArgumentParser(description="Эксперимент с качеством распознавания речи")
    sub = p.add_subparsers(dest="mode", required=True)

    m = sub.add_parser("mic", help="запись с микрофона")
    m.add_argument("--phrase", required=True, help="тестовая фраза")
    m.add_argument("--n", type=int, default=10, help="повторов на условие")
    m.add_argument("--durations", type=float, nargs="+", default=[0.5, 2.0],
                   help="значения adjust_for_ambient_noise")
    m.add_argument("--conditions", nargs="+", help="названия условий (тихо, шум)")

    f = sub.add_parser("files", help="WAV-файлы по манифесту")
    f.add_argument("manifest", help="CSV: file;condition;expected")

    args = p.parse_args()
    if args.mode == "mic":
        run_mic(args)
    else:
        run_files(args)


if __name__ == "__main__":
    main()
