# Benchmarks

What did the rebuild change, in numbers? Version 1 and version 2 were run on the same German recordings. Everything
here was measured with the scripts in [bench/](../bench/README.md), nothing is quoted from papers or model cards. The
raw results are in [bench/results.json](../bench/results.json).

The short version:

- **Recording a lesson got much better.** In simulated lessons in a quiet room, the word error rate of the
  teacher's text is 11.7 percent in version 2 and 69.1 percent in version 1. Of what others say, 1.8 percent stay in
  that text, before it was 17.7. With loud background noise the word error rate is 22.0 percent against 91.2, which is
  better and still not good.
- **A whole lesson of 60 or 90 minutes works.** The teacher stays one voice until the end and nothing gets worse over
  time. In a loud room with twelve students, all of them unknown to the program, 98 percent of the teacher's words are
  kept and 5 percent of what the others say slips in. One student has no voice of their own there, and every fourth word
  of the students has no name.
- **Text while speaking** has about a fifth of the errors.
- **Imported files are a draw.** The larger Whisper model that version 1 used for them is as good, in a quiet room and
  with people talking in the background.
- **An hour of recording** is ready after 93 seconds on a MacBook with an M5 chip, with a peak of 2.6 GB of memory.

## Speech recognition

Two sets of recordings, both CC BY 4.0:

- **Audiobooks**: the German test part of Multilingual LibriSpeech, 150 passages of 10 to 20 seconds, 5 from each of its
  30 speakers. Old novels, long sentences, home recordings.
- **Modern sentences**: the German test part of FLEURS, 100 different sentences from Wikipedia style texts, each read
  once.

The two versions work in two situations, so they are compared in two pairs. **Live** is what appears while someone is
speaking. **Files** is what happens to an imported recording, and in version 2 also to every finished live recording.

<!-- table:speech -->
| Word error rate in percent | audiobooks | modern sentences |
| :--- | ---: | ---: |
| VoiceNotes 1 live: Whisper small in 3 s pieces | 30.9 (27.3 to 35.1) | 35.2 (30.7 to 39.9) |
| VoiceNotes 2 live: Parakeet on whole utterances | 6.6 (5.0 to 8.4) | 6.0 (4.6 to 7.6) |
| VoiceNotes 1 files: Whisper medium | 6.6 (5.3 to 8.1) | 4.7 (3.7 to 5.8) |
| VoiceNotes 2 files: Parakeet, full precision | 5.6 (4.4 to 6.8) | 5.1 (4.0 to 6.2) |
| VoiceNotes 2 files: Parakeet int8 | 5.8 (4.6 to 7.0) | 5.7 (4.6 to 6.9) |
| VoiceNotes 2, whole program | 5.7 (4.5 to 6.8) | 4.6 (3.5 to 5.7) |
<!-- end -->

The numbers in brackets are 95 percent intervals from resampling whole speakers (audiobooks) or sentences (FLEURS).

- **Live, version 2 makes about a fifth of the errors.** Compared clip by clip, 21 percent of the errors are left on
  audiobooks (17 to 26) and 17 percent on modern sentences (13 to 21).
- **For files it is a draw.** Whisper medium was a good model and still is. Version 2 makes 15 percent fewer errors on
  audiobooks (5 to 26). On modern sentences it makes 7 percent more, but the interval goes from 16 percent fewer to 38
  percent more, so nothing is proven there. In version 2 a live recording gets this quality too, because it is
  transcribed again as a whole when it is finished. Version 1 kept the live text.
- "int8" is the smaller model file for computers without an Apple chip. It costs 0.2 points on audiobooks and 0.6 on
  modern sentences.
- "Whole program" is version 2 as it runs on a Mac, with the MLX version of the model. The other rows of version 2 were
  computed on a PC. The results agree, so the numbers from the PC hold for the Mac.
- Whisper large-v3-turbo was meant to be in this table as a reference and was not measured.

### Is the old live number fair?

It is high enough to deserve a second look, so this is how it was made:

- The clips are fed to a copy of the old recorder in blocks of 0.1 seconds. It cuts exactly as the application did:
  after 3 seconds, or after 1 second if 0.8 seconds of silence follow, with the same loudness limits.
- Whisper small gets the same settings, the same levels and the same prompt. The last 300 characters it has heard are
  carried over from piece to piece within one clip and forgotten at the end of it.
- When a recording was stopped, the old application threw the last unfinished piece away. The main table keeps this
  piece, in favour of version 1. The table below shows both.
- The table also shows the same model with the same settings on clips that were not cut. The difference is the price of
  cutting speech every three seconds without looking at the words.

<!-- table:ablation -->
| Version 1 live, word error rate | last piece kept | last piece lost, as in the app | same clip not cut |
| :--- | ---: | ---: | ---: |
| audiobooks | 30.9 (27.3 to 35.1) | 35.1 (31.9 to 38.8) | 20.1 (15.7 to 24.7) |
| modern sentences | 35.2 (30.7 to 39.9) | 35.7 (31.7 to 40.2) | 13.4 (10.7 to 16.6) |
<!-- end -->

- Cutting in the middle of words costs a lot. Without the cuts, the same model makes about a third fewer errors on
  audiobooks and about 60 percent fewer on modern sentences.
- The cuts are not everything. Even without them, the small model with these settings makes two to three times as many
  errors as version 2. On audiobooks it then skips every tenth word.
- The lost last piece costs four points on audiobooks. On modern sentences it makes no measurable difference,
  because only 25 of the 100 recordings had words in that piece.

### Babble

Six other people talk in the background, mixed from recordings of speakers who appear nowhere else in this test. 90
passages and 60 sentences at each level. At 0 dB the background is as loud as the speaker.

The error is split into three parts: words written down wrongly, words missing, and words added. Writing down what
somebody else says in a pause would be no mistake for this program, it is meant to write down everybody and sort by
voice afterwards. "Main voice kept" shows what is left after that sorting.

<!-- table:noise -->
| Speech | Wrong + missing + added words in percent | 20 dB | 10 dB | 0 dB |
| :--- | :--- | ---: | ---: | ---: |
| audiobooks | VoiceNotes 1 live: Whisper small in 3 s pieces | not measured | **48.5** = 30.7 + 6.4 + 11.4 | not measured |
| audiobooks | VoiceNotes 2 live: Parakeet on whole utterances | **6.7** = 5.3 + 0.7 + 0.7 | **9.4** = 7.5 + 0.9 + 0.9 | **61.0** = 27.1 + 30.9 + 3.0 |
| audiobooks | VoiceNotes 1 files: Whisper medium | not measured | **11.9** = 9.3 + 1.1 + 1.5 | not measured |
| audiobooks | VoiceNotes 2 files: Parakeet, full precision | **6.5** = 5.3 + 0.8 + 0.5 | **9.3** = 7.4 + 0.9 + 0.9 | **60.7** = 27.0 + 30.6 + 3.0 |
| audiobooks | VoiceNotes 2, whole program | **7.1** = 5.3 + 0.9 + 0.8 | **10.1** = 7.7 + 1.1 + 1.3 | **63.3** = 25.1 + 36.1 + 2.0 |
| audiobooks | the same, main voice kept | **7.1** = 5.3 + 0.9 + 0.8 | **10.1** = 7.7 + 1.1 + 1.3 | **63.9** = 24.2 + 37.7 + 2.0 |
| modern sentences | VoiceNotes 1 live: Whisper small in 3 s pieces | not measured | **107.8** = 51.6 + 3.3 + 52.9 | not measured |
| modern sentences | VoiceNotes 2 live: Parakeet on whole utterances | **10.1** = 4.1 + 0.7 + 5.2 | **20.2** = 10.2 + 2.2 + 7.7 | **92.0** = 18.9 + 71.1 + 2.0 |
| modern sentences | VoiceNotes 1 files: Whisper medium | not measured | **17.0** = 12.7 + 1.6 + 2.7 | not measured |
| modern sentences | VoiceNotes 2 files: Parakeet, full precision | **10.4** = 4.2 + 0.8 + 5.4 | **19.3** = 10.2 + 2.2 + 6.9 | **92.0** = 20.2 + 69.8 + 2.0 |
| modern sentences | VoiceNotes 2, whole program | **7.5** = 4.6 + 0.6 + 2.4 | **17.3** = 9.9 + 2.6 + 4.8 | **93.2** = 20.5 + 70.4 + 2.2 |
| modern sentences | the same, main voice kept | **7.3** = 4.6 + 0.6 + 2.2 | **16.4** = 9.9 + 2.7 + 3.8 | **92.5** = 17.8 + 73.1 + 1.6 |
<!-- end -->

The old models were only measured at 10 dB.

- **Live, the picture is the same as in a quiet room**: version 2 makes about a fifth of the errors. The old live mode
  adds half as many words as were said in the modern sentences: sentences it repeats, and its own prompt ("Das ist eine
  Vorlesung oder Unterrichtsstunde auf Deutsch").
- **For files, nobody is ahead on modern sentences.** The whole program has 17.3 percent, Whisper medium 17.0. Version 2
  gets fewer words wrong or loses them (12.5 against 14.3), Whisper medium adds fewer (2.7 against 4.8). On audiobooks
  version 2 is ahead, 10.1 against 11.9.
- **Keeping only the main voice helps a little.** On modern sentences at 10 dB the total goes from 17.3 to 16.4. On
  audiobooks nothing changes at 20 and 10 dB. Most of these recordings last 10 to 20 seconds and the background is a mix
  of six people, so there is little to tell apart. The lessons below show what the sorting does with single voices.
- **At 0 dB nothing works.** Most of the speech is lost. The program cannot save a recording in which the room is as
  loud as the teacher.

### Invented English

The model chooses the language itself and cannot be told to stay with German. In the pauses of the babble recordings it
wrote phrases like "yeah, I think that's a good", which nobody had said. So version 2 got a filter: once it is clear
that a recording is in another language, an unsure English phrase is listened to again on its own and deleted if it
does not come out the same. This table shows the same recordings before and after, with the added words in brackets.

<!-- table:invented -->
| Speech | Word error rate (added words) | clean | 20 dB | 10 dB | 0 dB |
| :--- | :--- | ---: | ---: | ---: | ---: |
| audiobooks | live | 6.6 (0.8) → **6.6 (0.7)** | 7.0 (1.0) → **6.7 (0.7)** | 9.5 (1.0) → **9.4 (0.9)** | 61.1 (3.3) → **61.0 (3.0)** |
| audiobooks | files | 5.6 (0.5) | 6.8 (0.8) → **6.5 (0.5)** | 9.3 (0.9) | 60.9 (3.3) → **60.7 (3.0)** |
| audiobooks | whole program | 5.7 (0.5) | 7.2 (0.9) → **7.1 (0.8)** | 10.6 (1.7) → **10.1 (1.3)** | 63.7 (2.4) → **63.3 (2.0)** |
| audiobooks | the same, main voice kept | 5.7 (0.5) | 7.2 (0.9) → **7.1 (0.8)** | 10.6 (1.7) → **10.1 (1.3)** | 64.3 (2.3) → **63.9 (2.0)** |
| modern sentences | live | 6.0 (0.8) | 10.6 (5.7) → **10.1 (5.2)** | 23.5 (11.1) → **20.2 (7.7)** | 92.0 (2.0) |
| modern sentences | files | 5.2 (0.7) → **5.1 (0.6)** | 11.6 (6.5) → **10.4 (5.4)** | 23.1 (10.8) → **19.3 (6.9)** | 91.9 (2.0) → **92.0 (2.0)** |
| modern sentences | whole program | 4.6 (0.4) | 10.5 (5.3) → **7.5 (2.4)** | 21.5 (9.0) → **17.3 (4.8)** | 93.4 (2.5) → **93.2 (2.2)** |
| modern sentences | the same, main voice kept | 4.6 (0.4) | 7.6 (2.4) → **7.3 (2.2)** | 18.9 (6.2) → **16.4 (3.8)** | 92.7 (1.8) → **92.5 (1.6)** |
<!-- end -->

- **The filter costs almost nothing.** Wrong and missing words together grow by two words at most in any of these
  fields. In the recordings without noise it deleted two phrases, "What's the one?" and "We're going to.", and nobody
  had said them.
- **It helps where the problem was.** In the whole program 14 of the 60 modern sentences at 10 dB had more than three
  added words, now it is 6. In about four of them there still is English that nobody said.
- The idea for the filter came from these recordings, so expect a little less from it elsewhere.
- Nobody told version 2 that the recordings are German, because the program finds out by itself unless somebody
  chooses a language. With German chosen the results differ by 0.2 points at most. At 0 dB it is often not clear which
  language it is. With German chosen the filter deletes more there, but the total stays nearly the same.

## The old text correction

Version 1 ran several sets of rules over every text to repair it. Here they were given the correct reference texts, in
which there is nothing to repair. Every changed word is therefore damage, apart from numbers written as digits, which
are counted separately.

<!-- table:correction -->
| Rules | Text | Words | Numbers turned into digits | Other words changed | Passages with a changed word |
| :--- | :--- | ---: | ---: | ---: | ---: |
| basic rules | audiobooks | 42798 | 170 | 84 | 5.9 % |
| basic rules | modern sentences | 7555 | 36 | 6 | 1.7 % |
| all rules, as in the application | audiobooks | 42798 | 170 | 138 | 9.3 % |
| all rules, as in the application | modern sentences | 7555 | 36 | 7 | 2.0 % |
<!-- end -->

- The damage to the wording is small: about one word in 300 in the audiobooks, one in 1,000 in the modern sentences.
  Still, every eleventh passage of the audiobooks has a word that was changed for the worse.
- What was changed is often odd. "gleich" became "=", "zur rechten Zeit" became "zur Rechtschreibungn Zeit", "sein
  Geschäft war eben vollendet" lost its "eben", "nein, nein" lost one "nein", and "als ich meinen Fähigkeiten" became
  "als n Fähigkeiten".
- The larger damage does not show up in a word error rate. In notes of twelve modern sentences, 40 percent of the
  sentence ends disappeared: the rules turned a full stop before a word like "Er", "Wenn" or "Es" into a comma.
- Did the rules repair real recognition errors? No. On the output of all three systems, old live, old files and new, the
  word error rate stayed the same or rose by 0.1 points. It never fell.

That is why version 2 has none of these rules. Version 1 could also send its text through a local language model if one
was installed. That step was not measured.

## Telling voices apart

An encoder turns a piece of speech into a vector. Two pieces from one person should give similar vectors. The equal
error rate is the point at which as many pairs from one person are missed as pairs from two people are confused; lower
is better. 30 speakers from the test part, 20 pieces each, 179,700 pairs per column.

"Babble" is 10 dB above six other voices. "Room" adds echo and ventilation noise, and gives every speaker the same
microphone characteristics, because otherwise an encoder could recognise the microphone instead of the person.

<!-- table:encoders -->
| Equal error rate in percent | clean 1.5 s | clean 3 s | clean 6 s | babble 1.5 s | babble 3 s | babble 6 s | room 1.5 s | room 3 s | room 6 s | MB |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ReDimNet2 B6 | 0.8 | 0.1 | 0.1 | 2.4 | 0.7 | 0.3 | 5.3 | 1.3 | 0.7 | 51.2 |
| ReDimNet2 B3 fp16 | 1.4 | 0.5 | 0.2 | 2.5 | 0.9 | 0.6 | 6.3 | 1.9 | 1.3 | 10.2 |
| 3D-Speaker CAM++ Chinese and English | 3.4 | 1.2 | 0.6 | 5.4 | 2.3 | 1.2 | 9.0 | 4.1 | 2.3 | 28.3 |
| WeSpeaker ResNet34-LM | 2.9 | 1.4 | 0.9 | 7.4 | 3.6 | 1.9 | 9.9 | 4.2 | 3.0 | 26.5 |
| 3D-Speaker CAM++ English | 3.3 | 1.3 | 0.8 | 8.5 | 4.7 | 2.7 | 9.7 | 4.3 | 3.2 | 29.6 |
| 3D-Speaker ERes2NetV2 | 3.7 | 2.1 | 1.6 | 7.6 | 3.5 | 2.1 | 10.4 | 5.0 | 3.2 | 71.4 |
| ECAPA as VoiceNotes 1 fed it | 4.1 | 2.0 | 1.2 | 9.3 | 4.3 | 3.3 | 11.4 | 5.2 | 3.6 | 83.3 |
| ECAPA-TDNN, plain input | 4.3 | 2.0 | 1.2 | 9.2 | 4.3 | 3.2 | 11.3 | 5.3 | 3.6 | 83.3 |
<!-- end -->

Version 2 uses **ReDimNet2 B3**. In babble it makes about a quarter of the mistakes of the encoder in version 1. The
8 bit file in the application has 16.7 MB, a fifth of the old one. The larger B6 is slightly better still, but the
intervals of the two overlap in babble and in the room, and its file is five times as large as the one measured here.
How long each encoder takes was not measured under equal conditions, so there is no column for it.

- Pieces of 1.5 seconds in a room with echo stay hard for every encoder. That is why version 2 learns the voices
  from longer passages and gives a short piece to the same person as its neighbours unless the difference is clear.
- Version 1 could use two voice models. ECAPA is what its normal installation used. The separate offline installer also
  tried to install NVIDIA TitaNet, which the program preferred if it was there. TitaNet was not measured, so the numbers
  for version 1 say nothing about it.
- Version 1 prepared the input of its encoder in an unusual way. The row with plain input shows that this did no harm.
- Version 1 compared every piece with an average of 30 seconds of the saved voice and accepted a similarity of 0.30 or
  more. For pieces of 3 seconds in which only one person speaks, that rejects 0.2 percent of the right voice and lets
  6 percent of other voices pass, 9 percent in babble. The threshold was too generous rather than too strict.

The original ReDimNet2 model is by PalabraAI (MIT). The ONNX file comes from `diarizeapp/redimnet2-b3-onnx`
(Apache 2.0). Its 8 bit version gives the same vectors as the 16 bit version measured here: similarity 0.9999 on
average, 0.9996 at worst.

## A simulated lesson

Twelve lessons of about six minutes, built from audiobook speakers. One teacher speaks most of the time, four to six
others interrupt with one to five seconds, sometimes before the teacher has finished. Everybody has a place in the
room, with echo and a loudness that fits it. "Quiet" has background noise 20 dB below the teacher, "busy" 10 dB. For
every word it is known who said it and when.

The speaker separation of version 2 was tuned on simulated lessons too, with the same room model. The voices in those
came from the dev part, and different settings were compared on the 30 speakers of the test part. So this is not neutral
ground for all lessons here:

- **Six lessons with new speakers**: from the training part of the corpus, 21 people who took no part in tuning or
  checking. A speech model may have been trained on these recordings, that is the drawback of this half.
- **Six lessons with known speakers**: from the test part, the same 30 people and partly the same recordings that the
  speaker separation was checked on. The lessons themselves are different.

The background talkers of both halves come from the dev part. The first half is the one to trust.

Version 1 gets 30 seconds of the teacher's voice first, as its enrolment did, and then deletes every three second piece
it does not recognise. Version 2 gets the same 30 seconds as a saved voice. It was also run without any preparation,
taking whoever speaks most, and gave exactly the same text in all 14 runs, so that needs no row of its own.

**Six lessons with new speakers**

<!-- table:new_speakers -->
| Room | System | Lessons | Teacher's words kept | in the worst lesson | Others let through | Word error rate, teacher only | Words in repeated sentences | Diarisation error |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | VoiceNotes 1, voice filter on | 6 | 97.5 % | 96.3 % | 17.7 % | 69.1 (54.6 to 84.1) | 27.6 % | does not exist |
| quiet | VoiceNotes 2, saved voice | 6 | 99.0 % | 98.2 % | 1.8 % | 11.7 (8.6 to 14.8) | 0.0 % | 4.2 |
| busy | VoiceNotes 1, voice filter on | 6 | 93.7 % | 87.7 % | 17.5 % | 91.2 (82.1 to 100.9) | 57.1 % | does not exist |
| busy | VoiceNotes 2, saved voice | 6 | 97.2 % | 94.4 % | 4.3 % | 22.0 (14.8 to 28.8) | 0.0 % | 9.9 |
<!-- end -->

**Lessons with known speakers**, as far as version 1 was run on them

<!-- table:known_speakers -->
| Room | System | Lessons | Teacher's words kept | in the worst lesson | Others let through | Word error rate, teacher only | Words in repeated sentences | Diarisation error |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | VoiceNotes 1, voice filter on | 2 | 97.4 % | 96.4 % | 25.4 % | 62.3 (47.1 to 74.7) | 13.4 % | does not exist |
| quiet | VoiceNotes 2, saved voice | 2 | 99.3 % | 99.2 % | 1.4 % | 10.8 (8.1 to 13.1) | 0.0 % | 5.9 |
<!-- end -->

- **The old filter did not lose the teacher.** It kept 97 percent of the words in the quiet room and 94 in the busy one.
  But about every sixth word of the others stayed in the text. More than half of these words sit in pieces of three
  seconds in which the teacher speaks as well, and version 1 could only keep or delete a piece as a whole. With
  version 2 it is about one word in 50 in the quiet room and one in 20 in the busy one.
- **The text was the real problem of version 1.** It gave Whisper the last 300 characters it had written as a hint for
  the next piece. With echo in the room the model starts to copy the hint instead of listening, and the copy becomes the
  next hint. In one of the quiet lessons most of the text is the same sentence again and again. The column with repeated
  sentences shows how much of the text consists of such copies. In the short clean clips of the first section it is only
  3 percent, so that section is kinder to version 1 than a lesson.
- **Version 2 is not good in the busy room either.** Every fifth word of the teacher is wrong or missing there.
- Version 2 found the right number of people in 4 of the 6 quiet and 3 of the 6 busy lessons with new speakers. In the
  others it found one or two people too many. The right number does not mean the right people: in two of the busy
  lessons one student has no voice of their own. Of all words the students say in a busy lesson, 16 percent stand
  under somebody else's name and 20 percent under nobody's. In the quiet room it is 6 percent each.
- Both texts are what ends up in the note: in version 1 the live text, here before its text correction, in version 2 the
  transcription after the recording has ended. The optional language model that could polish the text of version 1 was
  not measured.

### A whole lesson

A real lesson lasts 45 to 90 minutes, not six. So three long lessons were built and given to the program in one piece,
each with a teacher and twelve students who interrupt. Rooms, echo and noise follow the same rules as in the short
lessons.

The voices come from the training part of the corpus. The teachers have more than enough material, so none of their
sentences is heard twice. Each student has 24 recordings at most. A recording may come back once or twice, usually with
another part of it. The background talk repeats itself, about ten minutes are available from each voice.

The first busy hour showed a mistake: the program took different students for one person. The step that joins voices was
corrected because of that, and the correction was checked on the same 61 minutes, so this lesson is no neutral test any
more. Afterwards a new one was drawn, from two other files of the corpus, with 13 people who appear nowhere else in
these tests. Everything about it was fixed before anybody had looked at it, and there was no second draw. **"Unseen
speakers" is the row to trust.** It exists for the busy room only. The lesson of 91 minutes was not used for the
correction, but it shares eight of its twelve students with the first hour.

One thing is harder than in reality: the corpus takes almost every passage from another chapter, so a "voice" here has
been recorded on many days, not in one hour.

<!-- table:long_lessons -->
| Room | Length | Teacher's words kept | Others let through | Word error rate, teacher only | best and worst ten minutes | Diarisation error | People found/real | Voices found for the teacher |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | 6 minutes, 6 lessons | 99.0 % | 1.8 % | 11.7 |  | 4.2 | 7/7 7/7 6/5 5/5 6/6 7/6 | 1 |
| quiet | 61 minutes | 99.2 % | 1.4 % | 6.9 | 5.2 to 7.8 | 5.5 | 17/13 | 2 |
| quiet | 91 minutes | 98.8 % | 1.1 % | 12.7 | 11.4 to 14.5 | 5.9 | 18/13 | 1 |
| busy | 6 minutes, 6 lessons | 97.2 % | 4.3 % | 22.0 |  | 9.9 | 7/7 9/7 6/5 6/5 6/6 6/6 | 2 |
| busy | 61 minutes, unseen speakers | 97.9 % | 4.8 % | 18.2 | 16.2 to 20.7 | 11.8 | 18/13 | 3 |
| busy | 61 minutes | 98.6 % | 6.5 % | 12.8 | 9.2 to 16.8 | 10.8 | 15/13 | 2 |
| busy | 91 minutes | 98.2 % | 8.1 % | 21.9 | 18.3 to 24.6 | 11.3 | 21/13 | 2 |
<!-- end -->

- **The teacher stays one person for the whole lesson.** At most 16 of the teacher's words end up in another voice,
  out of more than 5,000 in every lesson. With a saved voice and without one the text is the same.
- **Nothing gets worse towards the end.** The error rate of single ten minute parts goes up and down without a trend.
  Differences between the lessons come from the readers: the teacher in the first 60 minute lesson speaks more clearly.
- **In a quiet room the teacher's text is as good as in a short lesson**, and every student has a voice. A few voices
  too many are found. They are splinters of real people, none has more than 40 words.
- **In a busy room 5 to 8 percent of what the students say stands in the teacher's text.** Half of that or more comes
  from one single student in each lesson, whose voice sounds like the teacher's in the noise.
- **In a busy room every fourth word of the students has no name.** It is in the text, but the program does not say
  whose it is.

This is what the changes since the first published version 2 brought, on the same recordings:

<!-- table:joining -->
| Room | Length | Others let through | Word error rate, teacher only | Diarisation error | People found/real | People without a voice of their own | Students' words in a wrong voice |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | 61 minutes | 1.5 % → **1.4 %** | 7.0 → **6.9** | 6.9 → **5.5** | 17/13 | 1 → **0** | 14.4 % → **8.8 %** |
| quiet | 91 minutes | 1.1 % | 12.7 | 5.8 → **5.9** | 18/13 | 0 | 9.1 % |
| busy | 61 minutes, unseen speakers | 5.1 % → **4.8 %** | 18.7 → **18.2** | 17.8 → **11.8** | 14/13 → **18/13** | 6 → **1** | 51.2 % → **14.8 %** |
| busy | 61 minutes | 17.1 % → **6.5 %** | 16.7 → **12.8** | 16.4 → **10.8** | 9/13 → **15/13** | 6 → **1** | 56.4 % → **22.6 %** |
| busy | 91 minutes | 8.5 % → **8.1 %** | 22.1 → **21.9** | 13.3 → **11.3** | 18/13 → **21/13** | 2 → **0** | 36.0 % → **22.5 %** |
<!-- end -->

- **It keeps the students apart.** With unseen speakers six of twelve students had no voice of their own, now it is one.
  Half of the students' words were in a wrong voice, now it is 15 percent.
- **It does little for the teacher's text.** Only the hour in which the mistake was found got much better there. With
  unseen speakers and in the 91 minutes the word error rate falls by less than half a point.
- It has a price. More words of the students are left without a name: 27 instead of 24 percent with unseen speakers, 25
  instead of 19 and 24 instead of 20 in the other two busy lessons. In the six short busy lessons the diarisation error
  went from 9.2 to 9.9 for the same reason, and their word error rate stayed the same.

Is it the length or the number of people that makes it hard? For this table the first 60 minute lesson was taken apart:
the teacher with only some of the students, and only a part of the hour, twelve random choices for each field. It shows
how many of the students' words end up in the voice of somebody else, before and after the correction.

<!-- table:crowd -->
| Room | Students | 6 minutes | 20 minutes | 60 minutes |
| :--- | ---: | ---: | ---: | ---: |
| quiet | 3 | 8 % | 6 % | 6 % |
| quiet | 5 | 13 % | 9 % | 8 % |
| quiet | 8 | 19 % | 13 % | 10 % |
| quiet | 12 | 20 % | 19 % → **16 %** | 12 % |
| busy | 3 | 12 % | 9 % | 15 % → **13 %** |
| busy | 5 | 34 % | 25 % → **23 %** | 23 % → **16 %** |
| busy | 8 | 26 % | 42 % → **35 %** | 35 % → **21 %** |
| busy | 12 | 38 % | 43 % → **33 %** | 55 % → **23 %** |
<!-- end -->

- More people mean more mistakes, in both rooms. The fields of the busy room jump around a little, twelve choices are
  not many.
- In a quiet room more time helps, because the program hears more of everybody. In a busy room with eight or twelve
  students an hour used to be harder than six minutes, now it is easier.
- The mistake was in the last step of the sorting, which joins voices that sound alike. In the noise two students were
  joined, the mixture sounded a little like a third one, and in the end like the teacher. Now two long voices are only
  joined if they are very similar.
- In short recordings the correction changes nothing, because nobody has spoken for long enough. Six minutes with twelve
  students in a busy room are still too much: 38 percent.

## Speed and memory

**A real hour takes 93 seconds.** That is the first of the 61 minute lessons in one piece, on a MacBook with an M5
chip and 16 GB, while a browser and a messenger were open. Recognition runs on its graphics part through MLX, speaker
separation on four processor threads. Loading the models is not included. The speed of version 1 was not measured.

<!-- table:long_speed -->
| Lesson | Priority | Recognition | Comparing voices | Sorting them | Writing the text | Seconds in total | Peak memory in MB |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 61 minutes, quiet | normal | 39.3 (18.1) | 53.3 (132.3) | 0.1 (0.1) | 0.1 (0.1) | 93 | 2609 |
| 6 minutes, quiet | background | 7.2 (5.5) | 19.1 (42.2) | 0.0 (0.0) | 0.0 (0.0) | 26 | 2025 |
| 61 minutes, quiet | background | 103.5 (62.5) | 338.1 (628.9) | 0.7 (0.5) | 0.5 (0.5) | 443 | 2548 |
| 61 minutes, busy | background | 87.0 (67.4) | 410.3 (641.4) | 0.9 (0.8) | 0.3 (0.3) | 499 | 2551 |
| 61 minutes, unseen speakers, busy | background | 119.2 (71.2) | 341.4 (680.8) | 0.9 (0.6) | 0.2 (0.2) | 462 | 2540 |
| 91 minutes, quiet | background | 101.7 (80.8) | 359.6 (810.2) | 3.1 (0.8) | 0.8 (0.4) | 465 | 2676 |
| 91 minutes, busy | background | 156.8 (108.3) | 434.7 (974.1) | 1.5 (1.4) | 0.6 (0.6) | 594 | 2836 |
<!-- end -->

The first row had normal priority, as in the program, and was run once. All others had background priority, which is
slower but leaves the computer free, so only compare them with each other. The numbers in brackets are processor
seconds.

- **The time grows with the length and not faster.** At normal priority an hour in one piece takes 91 seconds per hour
  of audio, a short lesson 86 (last table). In the background, 91 minutes take no more than 61 did in proportion.
- The background rows are rough. Other programs were working at the same time, and two runs of the same length differ
  by more than a quarter. The short lesson took 26 seconds here and 44 in an earlier run.
- Sorting the voices is the only step that grows faster than the length. It takes three seconds at most for 91 minutes.
- Memory grows slowly: 2.0 GB for six minutes, 2.5 to 2.6 for an hour, 2.7 to 2.8 for an hour and a half.

Before that, a lesson of six minutes had been run three times at normal priority and the middle result scaled to an
hour, with the first published version 2. It fits:

<!-- table:speed -->
| M5 MacBook, normal priority | Seconds for one hour of audio | Processor seconds for one hour | Peak memory in MB |
| :--- | ---: | ---: | ---: |
| Recognition | 41 | 19 | 2011 |
| Speaker separation | 51 | 124 | 475 |
| Everything | 86 | 136 | 2188 |
<!-- end -->

## Limits

- All of this is read speech. Nobody hesitates, breaks off or mumbles as people do in a real lesson, so expect
  worse numbers from every system in these tables.
- Babble, echo and lessons are simulated. They were chosen to be plausible and were not compared with a recording from
  a real classroom.
- There are only three long lessons. How good a single one is depends on who happens to sit in it, so the numbers show
  what can happen and are not averages.
- One language. German was tested because the notes are German.
- Librivox recordings and Wikipedia sentences are public, and nobody outside the companies knows whether a model has
  seen them in training. Whisper and Parakeet may both profit from that.
- Most audiobook speakers come with a single recording session. Recognising a voice weeks later, on another day and
  another device, is harder than what was measured here.
- When each word of a lesson was said was measured with Parakeet on the clean recording, before echo and noise were
  added. Version 2 uses the same model, so its word times may agree with the reference a little better than those of
  another model would.
- The rooms in the simulated lessons follow the same model that version 2 was tuned with. Only the speakers and the
  texts are new to it.
- Texts are compared without punctuation and capital letters. "19." and "neunzehnten", "10:30 Uhr" and "zehn Uhr
  dreißig", ß and ss count as equal, and so do old and new spelling. Compound words written apart count as errors for
  everyone.
- The old Whisper models ran on a graphics card here and on the processor in the application, both with 8 bit weights.
  For the live model this was checked with 15 audiobook passages: 34.7 percent word error rate on the card, 40.2 on the
  processor, and the same text in only 2 of 15. So the card is not a disadvantage for version 1. For Whisper medium this
  check was not made.
