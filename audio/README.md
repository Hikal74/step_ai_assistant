# Аудиофайлы для режима без микрофона

Положи сюда записи в формате **WAV (PCM, моно, 16 кГц)** — например,
`privit.wav`, `spasibo.wav`, `aida_vremya.wav`. Файлы `.wav` не попадают в git,
потому что голос — это персональные данные.

Перевести запись с телефона в нужный формат:

```
ffmpeg -i zapis.m4a -ac 1 -ar 16000 privit.wav
```

Запуск:

```
python voice_assistant_final.py --no-wake audio/privit.wav audio/spasibo.wav
python voice_assistant_final.py          # без микрофона сам возьмёт все audio/*.wav
```

Для эксперимента уровня 3 положи записи в `audio/experiment/`, скопируй
`manifest.example.csv` в `manifest.csv`, поправь имена и запусти
`python stt_experiment.py files audio/experiment/manifest.csv`.
