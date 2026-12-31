# yt-transcript-search

Find YouTube videos by searching their transcripts. Give the command a video or playlist URL and a regular expression. It downloads manual and automatic subtitles with [yt-dlp](https://github.com/yt-dlp/yt-dlp), saves them as plain text, and prints the matching transcripts with the highest counts first.

## Quick example

From a checkout of this repository:

```bash
uv sync
uv run yt-transcript-search "https://www.youtube.com/watch?v=jNQXAC9IVRw" "elephant|zoo"
```

Example output:

```text
/path/to/cache/First lesson [aaaaaaaaaaa].txt:4
/path/to/cache/Second lesson [bbbbbbbbbbb].txt:1
```

## Installation

Run an isolated installation from the repository directory with either tool:

```bash
uv tool install .
```

```bash
pipx install .
```

Both install the `yt-transcript-search` command. You can also use `uv tool install git+<repository-url>` or `pipx install git+<repository-url>` with the URL of a published copy.

For development:

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Requirements

- Python 3.11 or newer.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp), installed automatically as a Python dependency. If YouTube changes how it serves subtitles, upgrade it with `uv tool upgrade yt-transcript-search --upgrade-package yt-dlp`, `pipx upgrade yt-transcript-search`, or, in a checkout, `uv lock --upgrade-package yt-dlp`.
- Internet access to fetch new subtitles. Cached transcripts are reused.
- FFmpeg is not needed because the tool downloads existing WebVTT subtitles and does not download or convert audio or video.
- The Python CLI does not need ripgrep. All searching uses Python's built-in `re` module.

## Usage

```bash
yt-transcript-search "<youtube-url>" "<regex>"
yt-transcript-search "https://www.youtube.com/playlist?list=<playlist-id>" "gradient descent|backprop"
yt-transcript-search "<youtube-url>" "bonjour" --lang fr --cache-dir ./transcripts
yt-transcript-search --help
```

You can run the same CLI as a module with `python -m yt_transcript_search`.

### Input

| Argument | Description |
| --- | --- |
| `url` | Required HTTP or HTTPS URL of a YouTube video, Short, playlist, or channel. |
| `regex` | Required case-insensitive [Python regular expression](https://docs.python.org/3/library/re.html). Quote it to protect it from the shell. |
| `--cache-dir DIR` | Directory used to store transcripts. |
| `--lang LANG` | Subtitle language code, such as `en`, `en-US`, or `ja`. Defaults to `en`. |

If the regular expression starts with a hyphen, put `--` before the positional arguments:

```bash
yt-transcript-search -- "<youtube-url>" "-term"
```

Each language request also includes variants with the same prefix. For example, `en` requests `en.*`, including `en-US` and `en-orig`.

### Output

Standard output contains one line per matching transcript:

```text
/absolute/path/to/Video title [video-id].txt:3
```

The count is the number of lines that match at least once. A line containing the keyword twice counts as one. Results are sorted from highest to lowest count, with ties sorted by file path. Transcripts without matches are omitted, so a search with no matches prints nothing to standard output.

Diagnostics and warnings go to standard error.

| Exit status | Meaning |
| --- | --- |
| `0` | Completed, including when there were no matches or no subtitles. |
| `1` | A download or file error occurred. If some transcripts are available after a download error, they are still searched and printed. |
| `2` | Invalid command-line arguments. |
| `130` | Interrupted by the user. |

## Configuration and cache

Cache location is chosen in this order:

1. `--cache-dir DIR`
2. The `YT_TRANSCRIPT_CACHE` environment variable
3. `~/.cache/yt-transcripts`

```bash
export YT_TRANSCRIPT_CACHE="$HOME/transcripts"
```

The cache contains UTF-8 text files named `Video title [video-id].txt`. English transcripts are stored directly in the cache directory. Other languages go into a subdirectory named after the requested language, such as `~/.cache/yt-transcripts/fr/`. When several subtitle variants are available for one video, the tool prefers the exact language, then the original-language variant, then the remaining variants in alphabetical order.

Cleaning removes timestamps, WebVTT headers, metadata, cue identifiers, and inline tags. It decodes HTML entities and keeps only the first occurrence of each identical line. Downloaded VTT files are deleted after conversion.

Videos with a cached transcript are skipped on later runs. Delete a text file to download that transcript again, or delete the cache directory to clear everything. The cache does not expire automatically.

Every run searches **all cached transcripts for the selected language**, including transcripts from earlier videos and playlists. Use separate cache directories to keep different collections apart.

The tool invokes yt-dlp with `--ignore-config`, so user yt-dlp configuration files do not change its behavior.

## Python API

```python
from pathlib import Path

from yt_transcript_search import search_transcripts, vtt_to_text
from yt_transcript_search.core import compile_pattern, fetch_transcripts

cache = Path("transcripts")
warning = fetch_transcripts("https://www.youtube.com/watch?v=jNQXAC9IVRw", cache)
if warning:
    print(warning)

for result in search_transcripts(cache, compile_pattern("elephant")):
    print(result.path, result.count)

text = vtt_to_text(Path("tests/fixtures/sample.vtt").read_text(encoding="utf-8"))
```

## Limitations

- Some videos have no subtitles, including live streams or videos with captions disabled. Private, deleted, and otherwise unavailable videos are skipped. Videos without subtitles are checked again on a later run.
- YouTube may throttle requests (HTTP 429) or show bot checks, especially for large playlists. The tool reports errors and does not repeatedly rerun failed downloads. Wait before trying again.
- Only English subtitles are downloaded and searched by default. Use `--lang` for another language.
- No YouTube API key or account configuration is needed. The tool depends on YouTube making the subtitles available publicly.
- Automatic captions can contain transcription errors. Because each repeated line is stored only once, counts can be lower than the number of times a phrase was spoken.
- Patterns are matched against individual lines, so a phrase split across two lines will not match.
- Python regular expressions differ in some details from ripgrep's syntax.
- The CLI prints matching files and counts only. Open a printed text file to read the transcript.

## Legacy Bash script

[`scripts/ytsearch.sh`](scripts/ytsearch.sh) is the original Bash version. It is only available in the source repository and requires Bash, the `yt-dlp` executable, ripgrep (`rg`), `sed`, and `awk`. It uses the same cache environment variable and default directory, supports English only, and keeps downloaded VTT files. The Python and Bash caches are compatible for English.

```bash
YT_TRANSCRIPT_CACHE="$HOME/transcripts" bash scripts/ytsearch.sh "<youtube-url>" "elephant|zoo"
```

## License

[MIT](LICENSE). Downloaded transcripts remain subject to the rights of their respective owners.
