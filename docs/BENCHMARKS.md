# Benchmarks

What did the rebuild change, in numbers? Version 1 and version 2 were run on the same German recordings. Everything
here was measured with the scripts in [bench/](../bench/README.md), nothing is quoted from papers or model cards. The
raw results are in [bench/results.json](../bench/results.json).

The short version:

- **Recording a lesson got much better.** In simulated lessons in a quiet room, the word error rate of the
  teacher's text is 11.7 percent in version 2 and 69.1 percent in version 1. Of what others say, 1.8 percent stay in
  that text, before it was 17.7. With loud background noise the word error rate is 22.1 percent against 91.2, which is
  better and still not good.
- **Text while speaking** has about a fifth of the errors.
- **Imported files are a draw.** The larger Whisper model that version 1 used for them is as good, and with people
  talking in the background sometimes better.
- **An hour of recording** is ready after about a minute and a half on a MacBook with an M5 chip, with a peak of 2.2 GB
  of memory.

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
| VoiceNotes 2 files: Parakeet, full precision | 5.6 (4.4 to 6.8) | 5.2 (4.1 to 6.4) |
| VoiceNotes 2 files: Parakeet int8 | 5.8 (4.6 to 7.0) | 5.7 (4.6 to 6.9) |
| VoiceNotes 2, whole program | 5.7 (4.5 to 6.8) | 4.6 (3.5 to 5.7) |
<!-- end -->

The numbers in brackets are 95 percent intervals from resampling whole speakers (audiobooks) or sentences (FLEURS).

- **Live, version 2 makes about a fifth of the errors.** Compared clip by clip, 21 percent of the errors are left on
  audiobooks (17 to 26) and 17 percent on modern sentences (13 to 21).
- **For files it is a draw.** Whisper medium was a good model and still is. Version 2 makes 15 percent fewer errors on
  audiobooks (5 to 26). On modern sentences it makes 10 percent more, but the interval goes from 14 percent fewer to 42
  percent more, so nothing is proven there. In version 2 a live recording gets this quality too, because it is
  transcribed again as a whole when it is finished. Version 1 kept the live text.
- "int8" is the smaller model file for computers without an Apple chip. It costs at most half a point.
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
| audiobooks | VoiceNotes 2 live: Parakeet on whole utterances | **7.0** = 5.3 + 0.7 + 1.0 | **9.5** = 7.5 + 0.9 + 1.0 | **61.1** = 27.7 + 30.2 + 3.3 |
| audiobooks | VoiceNotes 1 files: Whisper medium | not measured | **11.9** = 9.3 + 1.1 + 1.5 | not measured |
| audiobooks | VoiceNotes 2 files: Parakeet, full precision | **6.8** = 5.3 + 0.8 + 0.8 | **9.3** = 7.4 + 0.9 + 0.9 | **60.9** = 27.6 + 30.0 + 3.3 |
| audiobooks | VoiceNotes 2, whole program | **7.2** = 5.3 + 0.9 + 0.9 | **10.6** = 7.8 + 1.1 + 1.7 | **63.7** = 25.7 + 35.6 + 2.4 |
| audiobooks | the same, main voice kept | **7.2** = 5.3 + 0.9 + 0.9 | **10.6** = 7.8 + 1.1 + 1.7 | **64.3** = 24.8 + 37.2 + 2.3 |
| modern sentences | VoiceNotes 1 live: Whisper small in 3 s pieces | not measured | **107.8** = 51.6 + 3.3 + 52.9 | not measured |
| modern sentences | VoiceNotes 2 live: Parakeet on whole utterances | **10.6** = 4.1 + 0.7 + 5.7 | **23.5** = 10.2 + 2.2 + 11.1 | **92.0** = 18.9 + 71.1 + 2.0 |
| modern sentences | VoiceNotes 1 files: Whisper medium | not measured | **17.0** = 12.7 + 1.6 + 2.7 | not measured |
| modern sentences | VoiceNotes 2 files: Parakeet, full precision | **11.6** = 4.3 + 0.7 + 6.5 | **23.1** = 10.2 + 2.2 + 10.8 | **91.9** = 21.1 + 68.8 + 2.0 |
| modern sentences | VoiceNotes 2, whole program | **10.5** = 4.7 + 0.5 + 5.3 | **21.5** = 10.7 + 1.8 + 9.0 | **93.4** = 21.0 + 69.9 + 2.5 |
| modern sentences | the same, main voice kept | **7.6** = 4.7 + 0.5 + 2.4 | **18.9** = 10.7 + 1.9 + 6.2 | **92.7** = 18.3 + 72.6 + 1.8 |
<!-- end -->

The old models were only measured at 10 dB.

- **Live, the picture is the same as in a quiet room**: version 2 makes about a fifth of the errors. The old live mode
  adds half as many words as were said in the modern sentences: sentences it repeats, and its own prompt ("Das ist eine
  Vorlesung oder Unterrichtsstunde auf Deutsch").
- **For files, Whisper medium has the lower total on modern sentences**, 17.0 against 23.1. It gets slightly more words
  wrong or loses them (14.3 against 12.3), but it stays mostly silent in the pauses (2.7 percent added words against
  10.8). On audiobooks version 2 is ahead, 9.3 against 11.9.
- **Version 2 invents English in the pauses.** The added words are rarely what the German speakers in the background
  said. Mostly they are phrases like "yeah, I think that's a good". In 14 of the 60 modern sentences at 10 dB it added
  more than three words. The model chooses the language itself and cannot be told to stay with German.
- **Keeping only the main voice helps a little.** On modern sentences at 10 dB it removes a third of the added words and
  loses almost nothing of the speaker (1.8 to 1.9 percent missing). The total goes from 21.5 to 18.9, which is still
  not better than Whisper medium. On audiobooks nothing changes at 20 and 10 dB. Most of these recordings last 10 to 20
  seconds and the background is a mix of six people, so there is little to tell apart. The lessons below show what the
  sorting does with single voices.
- **At 0 dB nothing works.** Most of the speech is lost. The program cannot save a recording in which the room is as
  loud as the teacher.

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
taking whoever speaks most, and gave exactly the same text in all 24 runs, so that needs no row of its own.

**Six lessons with new speakers**

<!-- table:new_speakers -->
| Room | System | Lessons | Teacher's words kept | in the worst lesson | Others let through | Word error rate, teacher only | Words in repeated sentences | Diarisation error |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | VoiceNotes 1, voice filter on | 6 | 97.5 % | 96.3 % | 17.7 % | 69.1 (54.6 to 84.1) | 27.6 % | does not exist |
| quiet | VoiceNotes 2, saved voice | 6 | 99.0 % | 98.2 % | 1.8 % | 11.7 (8.6 to 14.8) | 0.0 % | 4.2 |
| busy | VoiceNotes 1, voice filter on | 6 | 93.7 % | 87.7 % | 17.5 % | 91.2 (82.1 to 100.9) | 57.1 % | does not exist |
| busy | VoiceNotes 2, saved voice | 6 | 97.4 % | 95.4 % | 4.6 % | 22.1 (14.8 to 28.8) | 0.0 % | 9.2 |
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
  others it found one or two people too many.
- Both texts are what ends up in the note: in version 1 the live text, here before its text correction, in version 2 the
  transcription after the recording has ended. The optional language model that could polish the text of version 1 was
  not measured.

## Speed and memory

<!-- table:speed -->
| M5 MacBook, normal priority | Seconds for one hour of audio | Processor seconds for one hour | Peak memory in MB |
| :--- | ---: | ---: | ---: |
| Recognition | 41 | 19 | 2011 |
| Speaker separation | 51 | 124 | 475 |
| Everything | 86 | 136 | 2188 |
<!-- end -->

One simulated lesson of six minutes, run three times, the middle result scaled to one hour. The computer is a MacBook
with an M5 chip and 16 GB. Recognition runs on its graphics part through MLX, speaker separation on four processor
threads. An hour of recording is ready after about a minute and a half.

The computer was not idle. Other programs were working at low priority the whole time, with a load average of about 15
on 10 cores, so these times are more likely too long than too short. A recording of a full hour in one piece was not
measured, and neither was the speed of version 1.

## Limits

- All of this is read speech. Nobody hesitates, breaks off or mumbles as people do in a real lesson, so expect
  worse numbers from every system in these tables.
- Babble, echo and lessons are simulated. They were chosen to be plausible and were not compared with a recording from
  a real classroom.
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
