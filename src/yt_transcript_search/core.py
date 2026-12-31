"""Fetch YouTube subtitles, convert them to plain text, and search the cache."""

from __future__ import annotations

import html
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_LANG = "en"
CACHE_ENV = "YT_TRANSCRIPT_CACHE"

_TIME = r"(?:\d+:)?\d{1,2}:\d{2}[.,]\d{3}"
_TIMING = re.compile(rf"^{_TIME}\s+-->\s+{_TIME}(?:\s|$)")
_TAG = re.compile(r"<[^>]*>")
_METADATA = re.compile(r"^(?:WEBVTT|NOTE|STYLE|REGION)(?:\s|$)")
_LANG = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
_VIDEO_ID = re.compile(r"\[([A-Za-z0-9_-]+)\]$")
_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "www.youtube-nocookie.com",
    "youtube-nocookie.com",
}


class SearchError(Exception):
    """An expected error that can be shown to the user without a traceback."""


@dataclass(frozen=True)
class Result:
    """The number of lines in one transcript that match a search."""

    path: Path
    count: int


def vtt_to_text(vtt: str) -> str:
    """Convert WebVTT content into plain text.

    Headers, metadata blocks, cue identifiers, timestamps, and inline tags are
    removed. HTML entities are decoded. Each repeated line is kept only at its
    first occurrence, which removes the rolling duplicates in automatic captions.
    The result ends with a newline unless it is empty.
    """
    normalized = vtt.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    seen: set[str] = set()

    for block in re.split(r"\n(?:[ \t]*\n)+", normalized):
        content = [line.strip() for line in block.split("\n") if line.strip()]
        if not content:
            continue
        first = content[0]
        if _METADATA.match(first):
            timing = next((i for i, line in enumerate(content) if _TIMING.match(line)), None)
            # Metadata blocks end at a blank line. Tolerate a header directly
            # followed by the first cue.
            if first.startswith("NOTE") or timing is None:
                continue
            content = content[timing:]
        timing = next((i for i, line in enumerate(content) if _TIMING.match(line)), None)
        if timing is not None:
            content = content[timing + 1 :]
        for line in content:
            if _TIMING.match(line) or re.match(r"^(?:Kind|Language):", line):
                continue
            cleaned = " ".join(html.unescape(_TAG.sub("", line)).split())
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                lines.append(cleaned)

    return "\n".join(lines) + "\n" if lines else ""


def validate_lang(lang: str) -> str:
    """Validate a language code such as en, en-US, or ja."""
    if not _LANG.fullmatch(lang):
        raise SearchError(f"invalid language code: {lang!r} (examples: en, en-US, ja)")
    return lang


def validate_url(url: str) -> str:
    """Accept HTTP(S) links to YouTube videos, playlists, or channels."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError as exc:
        raise SearchError(f"invalid URL: {url!r}") from exc
    if parts.scheme not in {"http", "https"} or host not in _YOUTUBE_HOSTS:
        raise SearchError(f"expected a YouTube video or playlist URL, got {url!r}")
    return url


def compile_pattern(pattern: str) -> re.Pattern[str]:
    """Compile a case-insensitive Python regular expression."""
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise SearchError(f"invalid regular expression {pattern!r}: {exc}") from exc


def resolve_cache_dir(cli_value: str | None = None) -> Path:
    """Resolve cache location from the CLI option, environment variable, or default."""
    value = cli_value or os.environ.get(CACHE_ENV) or "~/.cache/yt-transcripts"
    return Path(value).expanduser().absolute()


def language_dir(cache_dir: Path, lang: str = DEFAULT_LANG) -> Path:
    """Keep languages separate while storing default English in the cache root."""
    validate_lang(lang)
    return cache_dir if lang == DEFAULT_LANG else cache_dir / lang


def count_matches(text: str, pattern: re.Pattern[str]) -> int:
    """Count the lines containing at least one match, as ripgrep's -c does."""
    return sum(1 for line in text.split("\n") if line and pattern.search(line))


def search_transcripts(directory: Path, pattern: re.Pattern[str]) -> list[Result]:
    """Search every cached transcript, returning matches by descending count."""
    if not directory.is_dir():
        return []
    results: list[Result] = []
    for path in directory.glob("*.txt"):
        if path.name.startswith(".") or not path.is_file():
            continue
        count = count_matches(path.read_text(encoding="utf-8"), pattern)
        if count:
            results.append(Result(path=path, count=count))
    return sorted(results, key=lambda result: (-result.count, str(result.path)))


def _write_text(path: Path, content: str) -> None:
    """Write a file atomically so interrupted runs do not leave partial transcripts."""
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def convert_subtitles(directory: Path, lang: str = DEFAULT_LANG) -> None:
    """Convert downloaded VTT files into one plain-text transcript per video."""
    grouped: dict[str, list[tuple[str, Path]]] = defaultdict(list)
    for path in sorted(directory.glob("*.vtt")):
        if not path.is_file():
            continue
        stem = path.name[: -len(".vtt")]
        index = stem.rfind("].")
        if index < 0:
            continue
        base, subtitle_lang = stem[: index + 1], stem[index + 2 :]
        if _VIDEO_ID.search(base) and subtitle_lang.startswith(lang):
            grouped[base].append((subtitle_lang, path))

    def priority(item: tuple[str, Path]) -> tuple[int, str]:
        subtitle_lang = item[0]
        if subtitle_lang == lang:
            rank = 0
        elif subtitle_lang == f"{lang}-orig":
            rank = 1
        else:
            rank = 2
        return rank, subtitle_lang

    for base, variants in grouped.items():
        target = directory / f"{base}.txt"
        if not target.is_file():
            for _, path in sorted(variants, key=priority):
                text = vtt_to_text(path.read_text(encoding="utf-8-sig", errors="replace"))
                if text:
                    _write_text(target, text)
                    break
        for _, path in variants:
            path.unlink()


def cached_video_ids(directory: Path) -> list[str]:
    """Return video IDs of plain-text transcripts already stored in the cache."""
    ids: set[str] = set()
    for path in directory.glob("*.txt"):
        if path.is_file() and not path.name.startswith("."):
            match = _VIDEO_ID.search(path.stem)
            if match:
                ids.add(match.group(1))
    return sorted(ids)


def build_download_command(url: str, directory: Path, lang: str, archive: Path) -> list[str]:
    """Build the yt-dlp command that downloads subtitles without video or audio."""
    return [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--quiet",
        "--no-progress",
        "--skip-download",
        "--ignore-no-formats-error",
        "--write-auto-subs",
        "--write-subs",
        "--sub-langs",
        f"{lang}.*",
        "--sub-format",
        "vtt",
        "--socket-timeout",
        "30",
        "--retries",
        "1",
        "--extractor-retries",
        "1",
        "--no-abort-on-error",
        "--download-archive",
        str(archive),
        "--paths",
        str(directory),
        "--output",
        "%(title).150B [%(id)s].%(ext)s",
        "--",
        url,
    ]


def fetch_transcripts(url: str, directory: Path, lang: str = DEFAULT_LANG) -> str | None:
    """Fetch missing transcripts and return a warning if yt-dlp reports an error.

    The archive is rebuilt from existing text files on every run. Deleting a
    transcript causes it to be downloaded again, and videos without subtitles
    are checked again on later runs.
    """
    validate_url(url)
    validate_lang(lang)
    directory.mkdir(parents=True, exist_ok=True)
    convert_subtitles(directory, lang)

    warning: str | None = None
    with tempfile.TemporaryDirectory(prefix=".download-", dir=directory) as temporary:
        archive = Path(temporary) / "archive.txt"
        archive.write_text(
            "".join(f"youtube {video_id}\n" for video_id in cached_video_ids(directory)),
            encoding="utf-8",
        )
        command = build_download_command(url, directory, lang, archive)
        try:
            completed = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError as exc:
            warning = f"could not run yt-dlp: {exc}"
        else:
            if completed.returncode != 0:
                detail = completed.stderr.strip() or f"exit status {completed.returncode}"
                warning = f"yt-dlp could not fetch all subtitles:\n{detail}"
        finally:
            convert_subtitles(directory, lang)
    return warning
