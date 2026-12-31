from __future__ import annotations

import logging
import subprocess
import sys

import pytest

from voicenotes import awake
from voicenotes.awake import keep_awake


@pytest.fixture
def started(monkeypatch):
    processes = []
    start = subprocess.Popen

    def remember(command, **options):
        processes.append((command, start([sys.executable, "-c", "import time; time.sleep(60)"], **options)))
        return processes[-1][1]

    monkeypatch.setattr(awake.subprocess, "Popen", remember)
    return processes


def test_a_mac_stays_awake_only_as_long_as_needed(monkeypatch, started):
    monkeypatch.setattr(awake.sys, "platform", "darwin")
    with pytest.raises(ValueError, match="the lesson is over"), keep_awake():
        ((command, process),) = started
        assert command[:3] == ["/usr/bin/caffeinate", "-i", "-w"]
        raise ValueError("the lesson is over")
    assert process.returncode is not None


def test_other_systems_start_nothing(monkeypatch, started):
    monkeypatch.setattr(awake.sys, "platform", "linux")
    with keep_awake():
        assert started == []


def test_a_missing_helper_does_not_stop_the_recording(monkeypatch, caplog):
    monkeypatch.setattr(awake.sys, "platform", "darwin")
    monkeypatch.setattr(awake, "CAFFEINATE", "/nowhere/caffeinate")
    with caplog.at_level(logging.WARNING), keep_awake():
        pass
    assert "may fall asleep" in caplog.text
