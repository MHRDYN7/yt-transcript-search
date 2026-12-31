"""Command-line interface for yt-transcript-search."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __version__
from .core import (
    CACHE_ENV,
    DEFAULT_LANG,
    SearchError,
    compile_pattern,
    fetch_transcripts,
    language_dir,
    resolve_cache_dir,
    search_transcripts,
    validate_lang,
    validate_url,
)


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        prog="yt-transcript-search",
        description=(
            "Download and cache YouTube transcripts, then search all cached transcripts "
            "in the selected language. Prints path:count, highest count first."
        ),
        epilog=(
            "Use -- before the positional arguments if the regular expression starts with a hyphen."
        ),
    )
    parser.add_argument("url", help="YouTube video, playlist, or channel URL")
    parser.add_argument("regex", help="case-insensitive Python regular expression")
    parser.add_argument(
        "--cache-dir",
        default=None,
        metavar="DIR",
        help=f"cache directory (overrides {CACHE_ENV}; default: ~/.cache/yt-transcripts)",
    )
    parser.add_argument(
        "--lang",
        default=DEFAULT_LANG,
        metavar="LANG",
        help="subtitle language code (default: en)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse and validate command-line arguments."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        validate_url(args.url)
        validate_lang(args.lang)
        args.pattern = compile_pattern(args.regex)
        args.cache_dir = resolve_cache_dir(args.cache_dir)
    except SearchError as exc:
        parser.error(str(exc))
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit status."""
    args = parse_args(argv)
    try:
        directory = language_dir(args.cache_dir, args.lang)
        warning = fetch_transcripts(args.url, directory, args.lang)
        if warning:
            print(f"yt-transcript-search: warning: {warning}", file=sys.stderr)
            print("yt-transcript-search: searching available cached transcripts", file=sys.stderr)
        results = search_transcripts(directory, args.pattern)
        if not any(directory.glob("*.txt")):
            print(
                f"yt-transcript-search: no transcripts cached for language {args.lang!r}; "
                "the video may have no subtitles in this language",
                file=sys.stderr,
            )
        for result in results:
            print(f"{result.path}:{result.count}")
        sys.stdout.flush()
    except BrokenPipeError:
        return 0
    except (OSError, UnicodeError) as exc:
        print(f"yt-transcript-search: error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("yt-transcript-search: interrupted", file=sys.stderr)
        return 130
    return 1 if warning else 0
