"""Allow running the CLI with python -m yt_transcript_search."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
