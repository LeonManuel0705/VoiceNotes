from __future__ import annotations


class VoiceNotesError(RuntimeError):
    code = "failed"


class AudioError(VoiceNotesError):
    pass


class DamagedAudio(AudioError):
    code = "damaged"


class NoAudio(AudioError):
    code = "no_audio"


class TooLong(AudioError):
    code = "too_long"


class NoSpeech(AudioError):
    code = "no_speech"


class MicrophoneError(AudioError):
    code = "microphone"


class DiskFull(VoiceNotesError):
    code = "disk_full"


class ModelMissing(VoiceNotesError):
    code = "models_missing"


class ModelDownloadError(VoiceNotesError):
    code = "download_failed"
