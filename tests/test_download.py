import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from yt_transcript_search.cli import main
from yt_transcript_search.core import cached_video_ids, convert_subtitles, fetch_transcripts

URL = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
PLAYLIST = "https://www.youtube.com/playlist?list=PL123"


class FakeDownloader:
    """Simulate yt-dlp writing subtitle files and honoring its download archive."""

    def __init__(self, subtitles: dict[str, str]) -> None:
        self.subtitles = subtitles
        self.calls: list[list[str]] = []
        self.archives: list[str] = []
        self.returncode = 0
        self.stderr = ""

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        directory = Path(command[command.index("--paths") + 1])
        archive = Path(command[command.index("--download-archive") + 1]).read_text()
        self.archives.append(archive)
        for name, content in self.subtitles.items():
            video_id = name.rsplit("].", 1)[0].rsplit("[", 1)[1]
            if f"youtube {video_id}" + chr(10) not in archive:
                (directory / name).write_text(content, encoding="utf-8")
        return subprocess.CompletedProcess(command, self.returncode, "", self.stderr)


@pytest.fixture
def downloader(monkeypatch: pytest.MonkeyPatch, sample_vtt: str) -> FakeDownloader:
    fake = FakeDownloader({"First lesson [aaaaaaaaaaa].en.vtt": sample_vtt})
    monkeypatch.setattr("yt_transcript_search.core.subprocess.run", fake)
    return fake


def test_end_to_end_and_cache_reuse(
    downloader: FakeDownloader, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cache = tmp_path / "cache with spaces %"
    args = [URL, "machine learning", "--cache-dir", str(cache)]
    assert main(args) == 0
    transcript = cache / "First lesson [aaaaaaaaaaa].txt"
    first = capsys.readouterr()
    assert first.out == f"{transcript}:2" + chr(10)
    assert first.err == ""
    assert list(cache.iterdir()) == [transcript]
    content = transcript.read_text(encoding="utf-8")
    assert "WEBVTT" not in content and "-->" not in content

    command = downloader.calls[0]
    assert command[:3] == [sys.executable, "-m", "yt_dlp"]
    for flag in ["--skip-download", "--write-subs", "--write-auto-subs", "--ignore-config"]:
        assert flag in command
    assert command[command.index("--sub-langs") + 1] == "en.*"
    assert command[command.index("--sub-format") + 1] == "vtt"
    assert command[-2:] == ["--", URL]
    assert downloader.archives == [""]

    assert main(args) == 0
    assert downloader.archives[1] == "youtube aaaaaaaaaaa" + chr(10)
    assert transcript.read_text(encoding="utf-8") == content

    transcript.unlink()
    assert main(args) == 0
    assert downloader.archives[2] == ""
    assert transcript.exists()


def test_playlist_searches_whole_cache(
    downloader: FakeDownloader,
    sample_vtt: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("YT_TRANSCRIPT_CACHE", str(tmp_path))
    downloader.subtitles["Second [bbbbbbbbbbb].en-orig.vtt"] = (
        "WEBVTT" + chr(10) * 2 + "00:00:00.000 --> 00:00:01.000" + chr(10) + "machine learning"
    )
    previous = tmp_path / "Previous [ccccccccccc].txt"
    previous.write_text(chr(10).join(["machine", "learning", "machine learning"]), encoding="utf-8")

    assert main([PLAYLIST, "machine|learning"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"{previous}:3",
        f"{tmp_path / 'First lesson [aaaaaaaaaaa].txt'}:2",
        f"{tmp_path / 'Second [bbbbbbbbbbb].txt'}:1",
    ]


def test_other_language_is_separate(
    downloader: FakeDownloader, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "English [aaaaaaaaaaa].txt").write_text("shared", encoding="utf-8")
    downloader.subtitles = {
        "French [aaaaaaaaaaa].fr.vtt": "WEBVTT" + chr(10) * 2 + "shared français"
    }
    assert main([URL, "shared", "--lang", "fr", "--cache-dir", str(tmp_path)]) == 0
    french = tmp_path / "fr" / "French [aaaaaaaaaaa].txt"
    assert capsys.readouterr().out == f"{french}:1" + chr(10)
    assert french.read_text(encoding="utf-8") == "shared français" + chr(10)
    command = downloader.calls[0]
    assert command[command.index("--sub-langs") + 1] == "fr.*"
    assert downloader.archives == [""]


def test_variant_priority_and_unusual_title(tmp_path: Path, sample_vtt: str) -> None:
    base = "A.title.en [draft] [_-abc123XYZ]"
    (tmp_path / f"{base}.en.vtt").write_text(sample_vtt, encoding="utf-8")
    (tmp_path / f"{base}.en-orig.vtt").write_text("automatic", encoding="utf-8")
    (tmp_path / f"{base}.en-US.vtt").write_text("regional", encoding="utf-8")
    unrelated = tmp_path / "unrelated.vtt"
    unrelated.write_text("keep", encoding="utf-8")

    convert_subtitles(tmp_path)
    assert (tmp_path / f"{base}.txt").read_text(encoding="utf-8").startswith("welcome")
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([f"{base}.txt", "unrelated.vtt"])

    (tmp_path / f"{base}.en.vtt").write_text("replacement", encoding="utf-8")
    convert_subtitles(tmp_path)
    assert (tmp_path / f"{base}.txt").read_text(encoding="utf-8").startswith("welcome")


def test_fallback_to_nonempty_variant(tmp_path: Path) -> None:
    base = "Lecture [aaaaaaaaaaa]"
    (tmp_path / f"{base}.en.vtt").write_text("WEBVTT", encoding="utf-8")
    (tmp_path / f"{base}.en-US.vtt").write_text("regional", encoding="utf-8")
    (tmp_path / f"{base}.en-orig.vtt").write_text("original", encoding="utf-8")
    (tmp_path / "Empty [bbbbbbbbbbb].en.vtt").write_text("WEBVTT", encoding="utf-8")
    convert_subtitles(tmp_path)
    assert (tmp_path / f"{base}.txt").read_text(encoding="utf-8") == "original" + chr(10)
    assert cached_video_ids(tmp_path) == ["aaaaaaaaaaa"]
    assert not list(tmp_path.glob("*.vtt"))


@pytest.mark.parametrize("existing", [False, True])
def test_no_matches(
    downloader: FakeDownloader,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    existing: bool,
) -> None:
    if not existing:
        downloader.subtitles.clear()
    assert main([URL, "not present", "--cache-dir", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert ("no transcripts cached" in captured.err) is (not existing)


def test_partial_failure_preserves_downloads(
    downloader: FakeDownloader, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    downloader.returncode = 1
    downloader.stderr = "ERROR: HTTP Error 429: Too Many Requests"
    assert main([PLAYLIST, "welcome", "--cache-dir", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert captured.out == f"{tmp_path / 'First lesson [aaaaaaaaaaa].txt'}:1" + chr(10)
    assert "429" in captured.err
    assert len(downloader.calls) == 1


def test_failure_without_stderr(downloader: FakeDownloader, tmp_path: Path) -> None:
    downloader.returncode = 2
    warning = fetch_transcripts(URL, tmp_path)
    assert warning is not None and "exit status 2" in warning


def test_cannot_start_downloader(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise FileNotFoundError("missing interpreter")

    monkeypatch.setattr("yt_transcript_search.core.subprocess.run", fail)
    assert main([URL, "x", "--cache-dir", str(tmp_path)]) == 1
    assert "could not run yt-dlp" in capsys.readouterr().err


@pytest.mark.parametrize("interrupt", [False, True])
def test_leftover_subtitles_are_recovered(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    sample_vtt: str,
    capsys: pytest.CaptureFixture[str],
    interrupt: bool,
) -> None:
    leftover = tmp_path / "Interrupted [aaaaaaaaaaa].en.vtt"
    if not interrupt:
        leftover.write_text(sample_vtt, encoding="utf-8")

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        leftover.write_text(sample_vtt, encoding="utf-8")
        if interrupt:
            raise KeyboardInterrupt
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("yt_transcript_search.core.subprocess.run", run)
    status = main([URL, "welcome", "--cache-dir", str(tmp_path)])
    assert status == (130 if interrupt else 0)
    assert cached_video_ids(tmp_path) == ["aaaaaaaaaaa"]
    assert not leftover.exists()
    assert not list(tmp_path.glob(".download-*"))
    capsys.readouterr()


def test_cache_path_is_file(
    downloader: FakeDownloader, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "file"
    path.write_text("occupied", encoding="utf-8")
    assert main([URL, "x", "--cache-dir", str(path)]) == 1
    assert "error:" in capsys.readouterr().err
    assert not downloader.calls


def test_atomic_write_failure_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_vtt: str
) -> None:
    subtitle = tmp_path / "First [aaaaaaaaaaa].en.vtt"
    subtitle.write_text(sample_vtt, encoding="utf-8")

    def fail(*args: Any) -> None:
        raise OSError("disk error")

    monkeypatch.setattr("yt_transcript_search.core.os.replace", fail)
    with pytest.raises(OSError, match="disk error"):
        convert_subtitles(tmp_path)
    assert list(tmp_path.iterdir()) == [subtitle]
