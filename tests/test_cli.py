from pathlib import Path

import pytest

from yt_transcript_search.cli import build_parser, parse_args

URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def test_defaults(tmp_path: Path) -> None:
    args = parse_args([URL, "hello"])
    assert args.url == URL
    assert args.regex == "hello"
    assert args.lang == "en"
    assert args.cache_dir == tmp_path / "home" / ".cache" / "yt-transcripts"


@pytest.mark.parametrize(
    "url",
    [
        URL,
        "https://youtu.be/jNQXAC9IVRw",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/shorts/jNQXAC9IVRw",
        "https://m.youtube.com/watch?v=jNQXAC9IVRw",
        "https://www.youtube.com/@example",
    ],
)
def test_supported_urls(url: str) -> None:
    assert parse_args([url, "x"]).url == url


def test_options_before_or_after_positionals(tmp_path: Path) -> None:
    first = parse_args(["--cache-dir", str(tmp_path), "--lang", "fr", URL, "bonjour|salut"])
    second = parse_args([URL, "bonjour|salut", f"--cache-dir={tmp_path}", "--lang=fr"])
    assert first.cache_dir == second.cache_dir == tmp_path
    assert first.lang == second.lang == "fr"
    assert first.pattern.search("SALUT")


def test_cache_precedence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = tmp_path / "env"
    cli = tmp_path / "cli"
    monkeypatch.setenv("YT_TRANSCRIPT_CACHE", str(env))
    assert parse_args([URL, "x"]).cache_dir == env
    assert parse_args([URL, "x", "--cache-dir", str(cli)]).cache_dir == cli


def test_empty_environment_uses_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("YT_TRANSCRIPT_CACHE", "")
    assert parse_args([URL, "x"]).cache_dir == tmp_path / "home/.cache/yt-transcripts"


def test_expands_home(tmp_path: Path) -> None:
    assert parse_args([URL, "x", "--cache-dir", "~/subs"]).cache_dir == tmp_path / "home/subs"


def test_regex_starting_with_hyphen() -> None:
    assert parse_args(["--", URL, "-term"]).regex == "-term"


@pytest.mark.parametrize(
    "argv",
    [
        [],
        [URL],
        [URL, "x", "extra"],
        [URL, "["],
        [URL, "x", "--unknown"],
        [URL, "x", "--lang", "../outside"],
        [URL, "x", "--lang", ""],
        [URL, "x", "--lang", "all,en"],
        ["not a url", "x"],
        ["file:///tmp/video", "x"],
        ["https://youtube.com.example.org/watch?v=x", "x"],
        ["https://example.com/watch?v=x", "x"],
        ["http://[invalid", "x"],
        ["--", "--exec=bad", "x"],
    ],
)
def test_invalid_arguments(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    from yt_transcript_search.cli import main

    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error:" in captured.err


@pytest.mark.parametrize(
    ("option", "expected"), [("--help", "--cache-dir"), ("--version", "0.1.0")]
)
def test_help_and_version(option: str, expected: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args([option])
    assert exc.value.code == 0
    assert expected in capsys.readouterr().out
