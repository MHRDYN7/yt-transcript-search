"""Shared fixtures that keep every test offline and isolated."""

import socket
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Prevent tests from using the network, real downloads, or the user's cache."""

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("tests must not access the network or run real subprocesses")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.delenv("YT_TRANSCRIPT_CACHE", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


@pytest.fixture
def sample_vtt() -> str:
    return (Path(__file__).parent / "fixtures" / "sample.vtt").read_text(encoding="utf-8")
