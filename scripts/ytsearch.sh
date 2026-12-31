#!/usr/bin/env bash
# Usage: ytsearch.sh <video|playlist URL> <keyword regex>
# Cache location: YT_TRANSCRIPT_CACHE, or ~/.cache/yt-transcripts by default.
set -u

if [ "$#" -ne 2 ]; then
  echo "Usage: $(basename "$0") <video|playlist URL> <keyword regex>" >&2
  exit 2
fi

D="${YT_TRANSCRIPT_CACHE:-$HOME/.cache/yt-transcripts}"
mkdir -p "$D" || exit 1

yt-dlp -q --skip-download --write-auto-subs --write-subs --sub-langs "en.*" --sub-format vtt \
  --download-archive "$D/.archive" --paths "$D" -o "%(title)s [%(id)s].%(ext)s" -- "$1"

status=$?

for f in "$D"/*.vtt; do
  [ -e "$f" ] || continue
  t="${f%%.en*}.txt"
  if [ ! -f "$t" ]; then
    sed -E '/-->|^WEBVTT|^Kind:|^Language:|^$/d;s/<[^>]*>//g' "$f" | awk '!s[$0]++' > "$t"
  fi
done

files=()
for f in "$D"/*.txt; do
  [ -e "$f" ] && files+=("$f")
done
[ "${#files[@]}" -gt 0 ] || exit "$status"

rg -i -H -c -- "$2" "${files[@]}" | sort -t: -k2 -nr
exit "$status"
