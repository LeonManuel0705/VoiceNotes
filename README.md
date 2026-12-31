# VoiceNotes

Records a lesson, writes down what everybody says and lets you keep the one voice you need. It runs
on your own computer and uploads nothing.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/note-dark.png">
  <img src="docs/images/note-light.png" alt="A biology lesson in VoiceNotes. The teacher's voice is selected, the text of the pupils is folded away into small coloured marks.">
</picture>

## The problem it was built for

Record a lesson from the third row and the teacher is one voice among twenty five. Ordinary
transcription turns that into a wall of text in which nobody knows who said what.

VoiceNotes gives every voice a colour. Tap the teacher and everyone else folds away, in the text, in
the waveform and in what you export. Tap again and they are back. Nothing is thrown away.

## Try it

```bash
git clone https://github.com/LeonManuel0705/VoiceNotes.git
cd VoiceNotes
./start.sh serve --demo
```

The first start installs about 800 MB of Python packages into the folder. The demo then opens a library
of example lessons, most of them German. It needs no microphone and no models, so it cannot transcribe
your own files. `./start.sh` without arguments starts the real thing and offers to download the models it
needs (2.5 GB, once).

You need Python 3.12 to 3.14 with SQLite 3.45 or newer, on macOS or Linux. `./start.sh doctor` checks
both. It is made for Macs with Apple Silicon and quick there. On other machines the same model runs on
the processor.

## What it does

**Records without losing anything.** Audio goes to disk while it is being recorded. Close the tab,
let the computer crash, unplug the microphone in the middle: what was said until then is there, and
the recording goes on with the next microphone it finds.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/recording-dark.png">
  <img src="docs/images/recording-light.png" alt="A running recording. Three voices in three colours, the current sentence is still being written.">
</picture>

**Tells voices apart.** Nobody has to train anything first. Give a voice a name and choose
*Remember this voice*, and it is recognised in every later recording.

**Takes you to the moment.** Click a word and playback goes there. Search finds "synthese" inside
"Photosynthese" and jumps to the second it was said.

**Sums up, with proof.** A small language model on your computer writes a summary and lists homework
and exam dates. Every task has to match a sentence in the transcript, and one click takes you there. The
model is optional (2.3 GB) and needs Apple Silicon.

**Hands it on.** Word, PDF, Markdown, text, subtitles (SRT, VTT) and JSON, one note or a whole folder.

**Learns your words.** "crisp er" becomes CRISPR, once you have told it.

German and English interface. The speech model understands 25 European languages.

## How good is it

Six simulated German lessons with 21 speakers nobody tuned the program on. Both versions heard 30
seconds of the teacher first and then had to deliver the teacher's text.

| | Version 1, quiet room | Version 2, quiet room | Version 1, busy room | Version 2, busy room |
|:---|---:|---:|---:|---:|
| Teacher's words that are kept | 97.5 % | **99.0 %** | 93.7 % | **97.2 %** |
| Words of other people let through | 17.7 % | **1.8 %** | 17.5 % | **4.3 %** |
| Word error rate of the teacher's text | 69.1 % | **11.7 %** | 91.2 % | **22.0 %** |

Version 1 did not lose the teacher. Its text was the problem: it fed its own last words back into the
speech model and got stuck, so in the busy room more than half of what it wrote was repetition. Version 2
reaches the same numbers without hearing the teacher first.

Those lessons last six minutes. In a simulated hour in the busy room with twelve students, all of them
new to the program, 98 % of the teacher's words are kept and 5 % of what the others say slips in. One
student gets no voice of their own, and one in four of the students' words stays without a name.

With one clear voice and no noise, the text that appears while recording has about a fifth of the errors
it had before (6 to 7 % instead of 31 to 35 %). For imported files it is a draw: version 1 already used a
bigger model there and was just as good. With six people talking in the background it was even better on
one of the two test sets.

An hour of audio takes about a minute and a half on a MacBook Pro with M5.

The scripts are in [bench](bench). All results, including the bad ones, are in
[BENCHMARKS.md](docs/BENCHMARKS.md).

## What it cannot do

* These numbers come from read speech and simulated classrooms. A real one is harder.
* When two people talk at the same time, only one of them is written down properly.
* In loud chatter the speech model makes up English phrases. A filter takes most of them out of a German
  text, but not all: with six people talking in the background, 6 of 60 recordings still had more than
  three words too many. Without the filter it was 14.
* Someone who says two words in a whole lesson may end up as *Unknown* or under a different name.
* The homework list is a help, not a promise. In sixteen lessons written for the test it found about half of
  the tasks (9 of 19), and 7 of its 16 entries were wrong. One click shows the sentence behind each of them.
* The summary is written by a small model and can be wrong. The transcript is next to it for a reason.

## Privacy

The server listens on `127.0.0.1` only. Requests from other websites are refused, and the page opens
only with a key that is made on your computer. It loads nothing from the internet and has no telemetry.
The only connection it ever opens is the model download you start yourself. Everything is in one folder
you can copy or delete: see [Where things are](docs/USAGE.md#where-things-are). The limits of this
protection are in [Security](docs/ARCHITECTURE.md#security).

Ask before you record other people.

## Inside

| Part | Built with |
|:---|:---|
| Speech to text | Parakeet TDT 0.6B v3, on MLX or ONNX Runtime |
| Finding speech | Silero VAD |
| Telling voices apart | ReDimNet2 B3 on ONNX Runtime, own clustering |
| Summaries | Qwen3 4B on MLX |
| Server | Python, Flask, SQLite with full text search, server sent events |
| Interface | HTML, CSS and JavaScript modules, no framework, no build step |

More than 1000 tests run without models or a microphone:

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

[Using VoiceNotes](docs/USAGE.md) · [Architecture](docs/ARCHITECTURE.md) ·
[Benchmarks](docs/BENCHMARKS.md)

## Version 1

The first version started in December 2025 with Whisper and a voice filter. The filter decided every three
seconds whether the right person was talking and deleted the rest. `./start.sh import-legacy` takes its notes
over.

## Licence

The code is MIT. Models are downloaded separately and have their own licences:
[Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA (CC BY 4.0),
[ReDimNet2](https://github.com/PalabraAI/redimnet2) by PalabraAI (MIT),
[ONNX version](https://huggingface.co/diarizeapp/redimnet2-b3-onnx) by diarizeapp (Apache 2.0),
[Qwen3](https://huggingface.co/Qwen/Qwen3-4B) by Alibaba (Apache 2.0). Silero VAD (MIT), the fonts
(SIL Open Font License) and the Phosphor icons (MIT) come with the code.
