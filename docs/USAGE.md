# Using VoiceNotes

## Start

```bash
./start.sh              # installs on the first run, then opens VoiceNotes in the browser
./start.sh serve --demo # an example library, no microphone and no models needed
./start.sh doctor       # checks Python, microphone, models and disk space
```

It needs Python 3.12 to 3.14.

The terminal prints a link with a key in it. The browser needs that link once and remembers it
afterwards, then `http://127.0.0.1:5252` is enough. In another browser, open the link again.

On the first start VoiceNotes offers the models it needs. They are downloaded once. After that you
can switch the network off.

macOS asks for the microphone the first time you record. The question appears for the program you
started VoiceNotes from, usually Terminal. If you said no: System Settings, Privacy & Security,
Microphone.

## Record

Press **Record**, or Shift and R. The text appears sentence by sentence, each voice in its own
colour. You can close the tab or reload the page, the recording keeps running. When you press
**Finish**, VoiceNotes listens to the whole recording once more, because voices can be told apart
better when all of it is known.

Existing audio and video files can be dropped anywhere on the page, or chosen with **Import**.

## Keep one voice

Tap a voice next to the transcript. Everyone else folds away, in the text and in the waveform.
Nothing is deleted, **All voices** brings them back.

From the menu of a voice you can

* give it a name and a colour,
* join it with another one, if one person was split into two,
* choose **Remember this voice**. From then on this person is recognised in every new recording.

If a passage belongs to someone else, open its menu and pick the right person. **Undo** appears for a
moment afterwards, and the menu can move it back later.

A word or two that fit nobody are marked **Unknown**. They fold away with the others when you keep one
voice, and you can give them to a person in the same way.

Exports contain what you see. Folded voices are left out unless you ask for them.

## Correct the text

Double click a passage or press E. Enter saves. **Restore original** in the menu of the passage
brings back what was recognised.

For words that keep going wrong, open **Voices** and add them to the vocabulary: *heard* "crisp er",
*written* "CRISPR". It applies to whole words in every new transcript.

## Keyboard

| Key | Does |
|:---|:---|
| `/` | search |
| `Shift` `R` | start recording |
| `Space` | play and pause |
| `←` `→` | skip 5 seconds |
| `↑` `↓` | previous and next turn |
| `1` to `8` | only this voice |
| `0` | all voices |
| `F` | follow along while playing |
| `E` | edit the text |
| `<` `>` | speed |
| `?` | show all shortcuts |

## Command line

```bash
./start.sh transcribe lesson.m4a                          # prints the text
./start.sh transcribe lesson.m4a --output lesson.docx     # Word, also pdf, md, srt, vtt, json
./start.sh transcribe *.m4a --format srt --output subtitles/
./start.sh transcribe lesson.m4a --only "Ms Lindner"      # one saved voice
./start.sh models list
./start.sh models download
./start.sh import-legacy ~/Documents/voice-notes          # notes from version 1
```

## Where things are

| | macOS | Linux |
|:---|:---|:---|
| Everything | `~/Library/Application Support/VoiceNotes` | `~/.local/share/voicenotes` |

Inside are `library.db` (SQLite), `recordings/`, `models/` and `key`. Recordings are FLAC, imported files
keep their format if a browser can play it. Set `VOICENOTES_HOME` to use
another folder. Copy that folder to make a backup, delete it to remove every trace.

Deleted notes stay in the trash for 30 days. It is in the settings.

## When something is wrong

**No microphone found.** Run `./start.sh doctor`. It names what is missing.

**Two voices became one, or one became two.** Join voices from the menu, or move single passages.
Very short interjections are hard to place, because there is too little sound to compare.

**The computer crashed during a recording.** Start VoiceNotes again. The recording is repaired and
transcribed.

**The page asks for a link.** Open the one the terminal printed. It changes only if you delete the
file `key`.

**Port 5252 is taken.** `./start.sh serve --port 5300`

## Recording other people

In many places you may only record people who agreed. In Germany recording a lesson secretly can be a
criminal offence (§ 201 StGB). Ask first.
