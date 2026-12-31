"""Download, cache, and search YouTube transcripts."""

from .core import Result, SearchError, count_matches, search_transcripts, vtt_to_text

__all__ = ["Result", "SearchError", "count_matches", "search_transcripts", "vtt_to_text"]
__version__ = "0.1.0"
