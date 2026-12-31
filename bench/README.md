# Benchmarks

These scripts produce every number in [docs/BENCHMARKS.md](../docs/BENCHMARKS.md). They compare version 1 of
VoiceNotes with version 2 on openly licensed German speech. The results are kept in `results.json`.

Audio, models and intermediate results are not part of the repository. They live in one folder, `bench/cache` unless
you choose another one:

```
export VOICENOTES_BENCH_HOME=/some/folder/with/15/GB
```

## Setup

```
python3 -m venv .venv
.venv/bin/pip install -e . -r bench/requirements.txt
cd bench
../.venv/bin/python fetch_models.py
../.venv/bin/python prepare_data.py
```

`fetch_models.py` needs about 7 GB, `prepare_data.py` downloads about 2.5 GB of speech: the German test and dev parts, a
small training sample and three files of the training part of
[Multilingual LibriSpeech](https://huggingface.co/datasets/facebook/multilingual_librispeech), and the German test part
of [FLEURS](https://huggingface.co/datasets/google/fleurs), both CC BY 4.0.

## One script per question

| Question | Command |
|:---|:---|
| How many words are wrong? | `python speech_recognition.py old_live new_live old_file new_file new_app --report` |
| Do the old models give the same text on a processor as on a graphics card? | `python processor_check.py` |
| What did the old text correction do to a correct text? | `python text_correction.py` |
| Which voice encoder tells people apart best? | `python voices.py` |
| How long does an encoder take on the processor? (not in the documentation) | `python encoder_speed.py` |
| What is left of the teacher after filtering a lesson? | `python lessons.py`, then `python classroom.py old_filter new_known_voice new_main_speaker --report` |
| Does a whole lesson of 60 or 90 minutes work as well as a short one? | `python lessons.py long60 long90 unseen60`, then `python long_lesson.py long60 long90 unseen60 --report` |
| Are many people harder than a long recording? | `python crowd.py` |
| How fast is the finished program, and how much memory does it need? | `python speed.py` |
| Write the tables into the documentation | `python tables.py` |

`new_app` is the whole program, with and without everybody but the main voice. `speech_recognition.py` also knows
`new_file_int8` (the smaller version of the new model), `old_live_uncut` (the old live model without the cuts every
three seconds) and `turbo` (Whisper large-v3-turbo as a reference, not in the documentation). Version 2 finds out the
language by itself, as the program does unless somebody chooses one. `new_live_german`, `new_file_german` and
`new_app_german` are the same with German chosen. `--conditions clean "10 dB"` limits the noise levels. `classroom.py`
can also run `old_unfiltered`, version 1 with its voice filter switched off (not in the documentation), and
`--lessons` and `--rooms` choose a part of the work. Its report compares all systems on the lessons that every one of
them has finished.

Entries of `results.json` that end in `_first` were measured in the same way with the first published version 2, the
source code of commit 34aa80f, with German chosen as the language. They are only there for comparison, no script
writes them again.

Every script saves what it has computed and continues there when it is started again. After a change to the program
its old output has to be deleted first. `long_lesson.py --label normal` keeps a run at normal priority apart from
those in the background, the label itself changes nothing. `--gpu` uses an NVIDIA card where the script offers it.
`VOICENOTES_BENCH_THREADS` sets the number of processor threads, 3 unless you change it. On Windows,
`VOICENOTES_BENCH_CUDA` may name a folder that contains the CUDA libraries.

`classroom.py`, `long_lesson.py`, `crowd.py`, `speed.py` and `new_app` run the real program from `src/voicenotes`.
They need its models, for example through `VOICENOTES_HOME=/some/folder voicenotes models download`.
`text_correction.py` reads files of version 1 from the history of this repository, so a shallow clone is not enough.

## Files

| File | Content |
|:---|:---|
| `legacy.py`, `legacy_corrector.py`, `legacy_app.py` | what version 1 did: the recorder that cuts every three seconds, the Whisper settings, the voice filter, the text rules |
| `acoustics.py` | babble, ventilation noise, room echo, one common microphone |
| `normalise.py`, `scoring.py` | fair comparison of two German texts, word error rate, bootstrap intervals |
| `encoders.py`, `features.py` | the voice encoders and their input |
| `lessons.py` | builds the simulated lessons with a known speaker for every word |
| `long_lesson.py` | runs long lessons in a process of their own, measures time and memory of every step and how the result changes over the hour |
| `crowd.py` | takes the 60 minute lesson apart into fewer students and shorter times, only for the speaker separation |
