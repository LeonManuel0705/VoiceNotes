# Architecture

VoiceNotes is a local web application. One Python process records, transcribes, separates speakers
and serves the interface on `127.0.0.1:5252`. Nothing listens on the network and nothing is sent
anywhere, apart from the one time model download the user starts.

## Principles

1. **Never throw speech away.** The first version decided every three seconds whether the right
   person was talking and deleted the rest. A wrong decision was unrecoverable. Now everything is
   transcribed, every segment knows its speaker, and "only this voice" is a view that can be
   switched off again.
2. **Never rewrite what was said.** Cleanup may fix spacing, apply the vocabulary the user taught it
   and drop hesitation sounds such as "ähm", which can be switched off. It does not guess. When a
   segment is edited by hand, the recognised text stays available.
3. **Never lose a recording.** Audio is written to disk while it is being recorded. A crash or a
   closed tab costs nothing, the recording is picked up on the next start.
4. **Never leave the machine.** Loopback only, no cross origin access, no external assets.

## Package layout

```
src/voicenotes/
  types.py       shared dataclasses and the engine protocols
  config.py      where data lives
  errors.py      everything that can go wrong for the user, each with a code
  models.py      which models this computer needs, downloading and checking them
  onnx.py        ONNX Runtime with its telemetry switched off
  awake.py       keeps a Mac awake while it records
  audio/         decode files, capture the microphone, find speech
  speech/        speech to words (Parakeet on MLX, Parakeet on ONNX, Whisper, demo)
  speakers/      voice embeddings, who spoke when, recognising known voices
  text/          cleanup, vocabulary, segment building
  insights/      summary, key points and tasks through a local language model
  pipeline.py    audio in, Analysis out
  live.py        a running recording
  store/         SQLite library, search, import of the first version
  services/      recorder, one background worker, event bus, exports, the model backend
  export/        Word, PDF, Markdown, text, SRT, VTT, JSON
  web/           Flask application, REST, event stream, static interface
  cli/           voicenotes serve | transcribe | import-legacy | models | doctor
  demo/          example library and a scripted backend for `serve --demo`
```

Dependencies point downwards only: `web` and `cli` know `services`, `services` knows `store`,
`pipeline`, `live`, `insights` and `export`. `pipeline` knows `audio`, `speech`, `speakers` and
`text`. None of those know the web or the database.

`services/backend.py` is the only door to the models. `LocalBackend` opens it to the real ones,
`DemoBackend` plays a script. With `VOICENOTES_DEMO_NOTICE=searching` (or `silent`, `switched`) its
recording has microphone trouble for 15 seconds after the first sentence. One worker thread does
everything heavy, one job after the other, and rests while a recording runs. The speech models and the
language model are never loaded together. A recording that starts during a summary takes over, the
summary begins again later. After five quiet minutes all models leave the memory.

## The pipeline

1. Decode to 16 kHz mono float32. Missing time in a file becomes silence, so every word keeps its place.
   Only audio and video containers are opened, no playlists, and nothing longer than 12 hours.
2. Find speech with Silero VAD.
3. Transcribe to words with timestamps, in pieces of up to 20 seconds that end in a pause. Where
   somebody speaks but no words came back, that part is transcribed a second time.
   Out of background chatter Parakeet makes English phrases nobody said. In a recording in another
   language, an English phrase the model is unsure of is heard once more on its own, unless clear English
   is spoken close to it. If the same words do not come back, it is left out. As long as it is not clear
   which language is spoken, or there is no word list for it, nothing is left out. Live, the last few
   hundred words decide on the language, because one short utterance is too little for that.
4. Embed passages of 1.2 to 6 seconds with ReDimNet2 and cluster them to find out who is there. Then
   embed windows of 1.5 seconds, give each to the closest voice and smooth the result into turns. How
   alike two pieces have to be depends on how long they are, because a short answer shows less of a
   voice. That is how students who never say more than one sentence still get their own speaker.
   Two voices that both speak for half a minute or more and about equally long have to be much more alike
   before they count as one person. A long voice does leave pieces of itself, two equally long ones are
   mostly two people. From half a minute on, the single windows count too: when those of one voice are
   clearly further away from the other than its own are, they stay apart, no matter how alike the
   averages look. A wrong join cannot be undone by hand, a missing one can.
5. Compare each cluster with the voices the user has saved.
6. Give every word a speaker, then cut segments at speaker changes, sentence ends and pauses.
   In a long recording a voice with fewer than three words, or with less than a word every two seconds,
   is breath or noise and not a person. Its words stay in the text without a speaker. The interface and
   the exports call them unknown, and they fold away as soon as somebody is hidden (`hidden.py`).
7. Clean the text.

`pipeline.analyse(audio, *, engine, encoder, voices, language, vocabulary, options, progress) -> Analysis`

A recording only ends when somebody stops it or the disk is full. If the microphone vanishes, silence
is written so the times stay right, and the chosen microphone and then the system default are tried
until one of them answers.

A running recording uses the same parts on finished utterances. When it stops, the whole recording
goes through the pipeline once more, because speaker separation is better when it can hear
everything.

## Library

SQLite with foreign keys on, WAL, `PRAGMA user_version` migrations. Before an update the library is
copied to `library.version-<n>.db`, foreign keys are checked before the update counts, and the copy is
deleted after 30 days.

| Table | Columns |
|:---|:---|
| `folders` | id, name, parent_id, created_at |
| `notes` | id, title, folder_id, status, source, language, requested_language, engine, duration, audio_file, error, error_code, broke_off, attempts, example, levels, signature, created_at, updated_at, deleted_at |
| `speakers` | id, note_id, position, label, named, voice_id, color, hidden, seconds, encoder, embedding |
| `segments` | id, note_id, position, start, end, speaker_id, recognised_id, merged, text, original, edited, confidence, words |
| `tags`, `note_tags` | id, name / note_id, tag_id |
| `voices` | id, name, color, encoder, embedding, seconds, created_at |
| `vocabulary` | id, heard, written, created_at |
| `insights` | note_id, summary, key_points, tasks, topics, model, fingerprint, hidden_segments, created_at |
| `settings` | key, value |
| `note_search`, `segment_search` | FTS5 over title and body, and over single segments, diacritics removed, ß as ss |
| `title_fragments`, `segment_fragments` | FTS5 trigrams over titles and segments, to find words inside compounds |

`status` is one of `recording`, `processing`, `ready`, `failed`. `source` is `microphone`, `file` or
`legacy`. `color` is a palette index from 0 to 7. Deleting a note sets `deleted_at`, it is purged
after 30 days together with its audio. After that the search tables are rewritten in small steps and
the journal is cut, so with `secure_delete` its words are gone from the file as well. Deleting a
folder moves its notes and folders one level up.

`language` is what the text is written in, `requested_language` what the running or next transcription
was asked for, null for automatic. They stay apart, so a failed attempt never relabels the old text.

`named` is set when a person gave the speaker its label, by renaming or remembering. Only such labels
survive a new transcription, even when the new pass takes that voice for noise. What the program
recognised by itself, in the live text or in an earlier pass, is replaced by what the new pass
recognises.

Audio stays as it was imported when browsers can play its container and codec
(`services/playback.py` holds the short list). Everything else, such as Apple Lossless or ADPCM, is
replaced by FLAC once its text is saved.

`recognised_id` is the speaker a segment was recognised with, a merge carries it along. `moved` in the
API says that `speaker_id` is another one, so somebody moved this segment by itself, and moving it back
clears it. `merged` marks segments that changed hands through a merge. An edited, moved or merged
segment makes a new transcription ask first. The demo keeps its own library in the
folder `demo` below the real one. An update builds it anew, unless it holds notes the demo did not
bring along (`example`).

`levels` holds the loudness of the 72 slices, `signature` is drawn from it whenever segments change
hands. `encoder` names the model behind a voice print, because prints of different models cannot be
compared. `attempts` counts starts of a transcription: a note that took the program down twice is
marked `interrupted` and not tried a third time by itself.

Every word of a search has to occur in the note, in any case and with or without umlaut dots. Words
of three letters and more are found inside others too, because German lives from compounds: "synthese"
finds "Photosynthese". Hits at the start of a word come first. Shorter words match as a whole, the
last one also as a beginning. ß and ss are the same, and "groesse" finds "Größe" as well. Notes from the
first version have no times, their segments all start at 0.

## HTTP API

JSON in, JSON out. Times are seconds as floats, dates are ISO 8601 UTC. Errors are
`{"error": {"code": "not_found", "message": "..."}}` with a matching status. `message` is English and
meant for the terminal, the interface translates by `code`:

| Status | Codes |
|:---|:---|
| 400 | `invalid` |
| 403 | `forbidden_host`, `forbidden_origin`, `key_required` |
| 404 | `not_found`, `no_audio` |
| 409 | `recording_active`, `no_recording`, `note_busy`, `has_edits`, `models_missing`, `download_failed`, `insights_unavailable`, `microphone`, `no_text`, `no_voice_print`, `name_taken`, `empty_folder`, `no_times` |
| 413, 415 | `too_large`, `unsupported_media_type` |
| 507, 500 | `disk_full`, `internal` |

One upload request may hold 4 GB. It is written straight to the disk of the library.

```
NoteSummary  {id, title, folder_id, status, source, language, engine, duration, has_audio, error,
              error_code, broke_off, example, created_at, updated_at, tags: [string],
              speakers: [Speaker], preview, signature}
Speaker      {id, position, label: string or null, voice_id, color, hidden, seconds}
Segment      {id, start, end, speaker_id, moved, text, original, edited, confidence,
              words: [[start, end, text], ...]}
Note         NoteSummary + {segments: [Segment], insights: Insights | null}
Insights     {summary, key_points: [string], tasks: [Task], topics: [string], model, created_at,
              outdated}
Task         {text, segment_id, start}, the sentence it was announced in. After a new transcription
              segment_id is null and start stays
Folder       {id, name, parent_id, notes: count}
Voice        {id, name, color, seconds, created_at}
VocabularyEntry {id, heard, written}
Model        {id, label, role: "speech" | "voices" | "insights", size_mb, required, state:
              "missing" | "downloading" | "ready" | "error", progress: 0..1, error, error_code}
Job          {note_id, kind: "transcription" | "insights", stage: as in note.progress or null,
              progress: 0..1}
Recording    {note_id, state: "recording" | "paused", elapsed, language, folder_id,
              notice: the last {code, device} still true or null,
              segments: [the payloads of recording.segment so far]}
```

`signature` shows who spoke when: 72 equal slices of the note, each `[speaker_id or null, level 0..1]`.
The list draws it as a small coloured waveform. It is empty until a note is ready. A slice of a long
lesson lasts half a minute, so giving each one to whoever talked most would erase every short answer.
Instead each speaker gets as many slices as their share of the talking time, at least one, placed
where they talked most, rarest speaker first. The rest belongs to the main speaker.

The texts of `words` joined with spaces give `text`, until somebody edits the segment.

`label` is null until somebody names the speaker or a saved voice is recognised. The interface and
the exports then write "Voice 1" or "Stimme 1" from `position`, which starts at 1.

A saved voice keeps the `color` of the speaker it was remembered from. Whoever is recognised as this
voice later gets the same colour, in a recording as well as in the finished note. Voices nobody has
saved start at palette place `note_id * 3 % 8` and take the next free colours, because the first
speaker of one lesson has nothing to do with the first speaker of another.

`error` of a failed note is English text for the terminal and the log. The interface translates
`error_code`: `damaged`, `no_audio`, `no_speech`, `too_long`, `models_missing`, `disk_full`, `interrupted` or
`failed`. `microphone` answers the start of a recording or arrives with `recording.failed`,
`download_failed` is the `error_code` of a model.

`broke_off` says that a recording ended by itself: `disk_full`, `microphone` or `failed`, otherwise
null. It has nothing to do with `error_code`: the final pass and every new transcription leave it
alone, until `PATCH` sets it to null.

`example` is true for the notes the demo brings along. Whatever is recorded or imported in the demo
gets a made up text and is not an example, in a real library it is always false.

A note that already has text never turns into `failed`. When a new transcription does not work out, or
the final pass after a recording, it stays `ready` with its old text and carries `error` and
`error_code` until the next transcription.

`outdated` is true when the visible text is no longer the one the summary was made from: somebody was
hidden, shown, merged or renamed, or a segment was edited. Titles, tags and colours do not matter. If
something is hidden now that was visible to the summary, exports leave the summary out, because it
could tell what that person said. `all=1` keeps it.

`snippet` in search results is plain text. The interface marks the words of the query itself.

The interface is served at `/`, its files under `/static/`. Views live in the URL hash.

| Method and path | Body or query | Answer |
|:---|:---|:---|
| `GET /api/status` | | `{version, demo, engine: {name, label}, recording: Recording or null, models: [Model], jobs: [Job]}`, the running job first, then the waiting ones |
| `POST /api/models/<id>/download` | | 202 Model |
| `GET /api/events` | | event stream |
| `GET /api/devices` | | `{devices: [{name, default}]}` |
| `POST /api/recording` | `{folder_id?, device?, language?}` | 201 Recording |
| `GET /api/recording` | | Recording or null |
| `POST /api/recording/pause`, `/resume` | | Recording |
| `POST /api/recording/stop` | | 202 NoteSummary |
| `DELETE /api/recording` | | 204, discards it |
| `POST /api/import` | multipart `files`, `folder_id?`, `language?` | 202 `{notes: [NoteSummary]}`, an empty file becomes a failed note (`damaged`) |
| `GET /api/notes` | `folder?`, `tag?`, `q?`, `deleted?` (`1` lists the trash) | `{notes: [NoteSummary + {matches?: [{segment_id, start, snippet}]}]}` |
| `GET /api/notes/<id>` | | Note |
| `PATCH /api/notes/<id>` | `{title?, folder_id?, tags?, broke_off?: null}` | NoteSummary |
| `DELETE /api/notes/<id>` | | 204, soft |
| `POST /api/notes/<id>/restore` | | NoteSummary |
| `POST /api/notes/<id>/retranscribe` | `{language?, discard_edits?}` | 202 NoteSummary, 409 `has_edits` when texts or voices were changed by hand and `discard_edits` is not true |
| `GET /api/notes/<id>/audio` | supports Range | audio |
| `GET /api/notes/<id>/peaks` | `n` (default 600) | `{peaks: [0..1]}` |
| `GET /api/notes/<id>/export` | `format`, `all?` | file, hidden speakers left out unless `all=1` |
| `POST /api/notes/<id>/insights` | | 202 |
| `PATCH /api/segments/<id>` | `{text?, speaker_id?}` | Segment |
| `POST /api/segments/<id>/revert` | | Segment |
| `PATCH /api/notes/<id>/speakers/<sid>` | `{label?, hidden?, color?}` | Note speakers `{speakers}`. Another `label` than the name of the linked voice clears `voice_id` |
| `POST /api/notes/<id>/speakers/<sid>/focus` | `{on}` | `{speakers}`, hides everyone else or shows all |
| `POST /api/notes/<id>/speakers/<sid>/merge` | `{into}` | Note. The result is hidden only if both were |
| `POST /api/notes/<id>/speakers/<sid>/remember` | `{name}` | 201 Voice, future recordings recognise it. 409 `no_voice_print` when the print comes from another voice model than the current one |
| `GET /api/voices`, `PATCH`, `DELETE /api/voices/<id>` | `{name?, color?}` | `{voices: [Voice]}`, Voice, 204 |
| `GET`, `POST /api/folders`, `PATCH`, `DELETE /api/folders/<id>` | `{name, parent_id?}` | deleting keeps the notes |
| `GET /api/folders/<id>/export` | `format` | one zip |
| `GET /api/tags` | | `{tags: [{name, notes}]}` |
| `GET`, `POST /api/vocabulary`, `DELETE /api/vocabulary/<id>` | `{heard, written}` | |
| `GET`, `PATCH /api/settings` | see below | whole settings object |

Settings: `interface_language` (`auto`, `en`, `de`), `theme` (`auto`, `light`, `dark`),
`speech_language` (`auto` or a language code of two or three letters, Parakeet knows 25 European
languages), `keep_audio` (bool), `drop_hesitations` (bool), `device` (name of the microphone or null for
the system default).

## Events

`GET /api/events` is a server sent event stream. Every event carries JSON.

| Event | Data |
|:---|:---|
| `recording.started`, `recording.paused`, `recording.resumed` | Recording |
| `recording.level` | `{level: 0..1, elapsed, speech}` about ten times a second |
| `recording.draft` | `{start, text}`, the sentence being spoken, replaced on every update |
| `recording.segment` | `{key, start, end, text, speaker: {key, position, label, color, voice_id} or null}` |
| `recording.stopped` | NoteSummary |
| `recording.notice` | `{code, device}` while the recording goes on. `silent`: only digital zeros arrive, `switched`: the chosen microphone is missing, `device` is used instead, `searching`: the microphone vanished and is being looked for, `clear`: all is well again |
| `recording.failed` | `{message, code}`, everything up to this moment is kept and processed |
| `note.progress` | `{note_id, stage: "decode" | "listen" | "speakers" | "write", progress: 0..1}` |
| `note.updated` | NoteSummary |
| `note.deleted` | `{note_id}` |
| `insights.progress` | `{note_id, progress}` |
| `insights.ready` | `{note_id, insights}` |
| `insights.failed` | `{note_id, code, message}` |
| `model.progress` | Model |
| `library.changed` | `{}`, folders, tags or saved voices changed |

A comment every 15 seconds keeps the stream open. A tab that stops reading loses levels and drafts
first. When 512 events wait for it, the server closes its stream, so a stuck tab never holds up a
recording. The browser reconnects by itself and then loads everything again.

A browser allows six connections to one host, so a hidden tab closes its stream. When it is visible
again it reconnects and loads status, library and the open note once more.

## Security

The server binds to loopback. Requests whose `Host` is not `127.0.0.1`, `localhost` or `[::1]` with
the right port are refused, which stops DNS rebinding. Requests that change something need a same
origin `Origin` or `Sec-Fetch-Site`. A strict content security policy allows only own files. Without
these three, any website open in the same browser could start the microphone or read the notes.

Other people and programs on the same computer reach the loopback address as well, so the server asks
for a key. It is random and lives in `key` in the library folder, readable for the owner only. `serve`
opens and prints `http://127.0.0.1:<port>/?key=...`, the server exchanges it for a cookie (`HttpOnly`,
`SameSite=Strict`, named after the port) and redirects to the address without the key. The cookie holds
a value derived from the key, never the key. Without the cookie `/api` answers `key_required` and `/`
explains where the link is. Only `/static/` is free, it holds nothing private. The demo has no key,
because it holds no real data. The key does not protect from programs that run as the same user, they
could read the library itself.

One limit remains: browsers send cookies to every port of a host. If another user of this computer runs
a server on `127.0.0.1` and you open it in the same browser, that server receives the cookie and can use
VoiceNotes with it until the file `key` is deleted and VoiceNotes starts again. On a computer shared with
people you do not trust, do not open their local addresses in this browser.

Nothing under `/api` may be stored by the browser (`no-store`), audio and exports included.

Reading is guarded too: `/api` refuses requests that a browser marks as coming from another site, so
nobody can embed a recording or measure it. No answer carries a CORS header. `running.lock` in the
library folder makes sure that only one server works on a library, and `port` tells a second start where
the first one runs. Ctrl+C, SIGTERM and closing the terminal window all end the server cleanly: a running
recording is saved first. Only `nohup` keeps it alive without its window.
