from pathlib import Path

import pytest

from yt_transcript_search import Result, SearchError, count_matches
from yt_transcript_search.core import compile_pattern, search_transcripts, vtt_to_text


def test_sample(sample_vtt: str) -> None:
    assert vtt_to_text(sample_vtt) == (
        "welcome to machine learning\n"
        "today we discuss neural networks\n"
        "Training & inference are different.\n"
        "MACHINE LEARNING is fun.\n"
    )


@pytest.mark.parametrize("vtt", ["", "WEBVTT", "WEBVTT\n\n", "\n  \n", "WEBVTT - title\n"])
def test_empty_content(vtt: str) -> None:
    assert vtt_to_text(vtt) == ""


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_line_endings_and_bom(sample_vtt: str, newline: str) -> None:
    encoded = "\ufeff" + sample_vtt.replace("\n", newline)
    assert vtt_to_text(encoded) == vtt_to_text(sample_vtt)


def test_metadata_blocks() -> None:
    vtt = (
        "WEBVTT\nKind: captions\nLanguage: en\n\n"
        "STYLE\n::cue { color: lime }\n\n"
        "REGION\nid:fred align:left\n\n"
        "NOTE\nA multiline comment\nabout the video\n\n"
        "intro-cue\n01:02.000 --> 01:03.000\nActual speech\n"
    )
    assert vtt_to_text(vtt) == "Actual speech\n"


def test_deduplicates_throughout_file_preserving_order() -> None:
    vtt = "second\nfirst\nsecond\n<c>first</c>\n  third   line \n"
    assert vtt_to_text(vtt) == "second\nfirst\nthird line\n"


def test_entities_and_unicode() -> None:
    vtt = "00:00:01.000 --> 00:00:02.000\n&lt;tag&gt; 日本語&nbsp;music &#39;yes&#39;\n"
    assert vtt_to_text(vtt) == "<tag> 日本語 music 'yes'\n"


def test_header_without_blank_separator() -> None:
    assert vtt_to_text("WEBVTT\n00:00.000 --> 00:01.000\nHello") == "Hello\n"


def test_numeric_spoken_text_is_preserved() -> None:
    assert vtt_to_text("1\n00:00:00.000 --> 00:00:01.000\n42\n") == "42\n"


@pytest.mark.parametrize(
    ("text", "pattern", "expected"),
    [
        ("", "cat", 0),
        ("Cat cat CAT\nno match\nCAT\n", "cat", 2),
        ("dog\ncat\nbird", "cat|dog", 2),
        ("catalog\ncat\n", r"\bcat\b", 1),
        ("alpha\nbeta\n", "^beta$", 1),
        ("c++\n", r"c\+\+", 1),
        ("ÉCOLE\n", "école", 1),
        ("\n\n", ".*", 0),
        ("hello", "missing", 0),
    ],
)
def test_count_matches(text: str, pattern: str, expected: int) -> None:
    assert count_matches(text, compile_pattern(pattern)) == expected


@pytest.mark.parametrize("pattern", ["[", "(", "*abc", "(?P<bad"])
def test_invalid_regex(pattern: str) -> None:
    with pytest.raises(SearchError, match="invalid regular expression"):
        compile_pattern(pattern)


def test_search_sorting_and_filtering(tmp_path: Path) -> None:
    contents = {
        "b.txt": "topic\n",
        "a.txt": "TOPIC\n",
        "z [12:34].txt": "topic\ntopic\ntopic\n",
        "none.txt": "unrelated\n",
        ".hidden.txt": "topic\n",
        "ignored.vtt": "topic\n",
        "fr/other.txt": "topic\n",
    }
    for name, content in contents.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (tmp_path / "directory.txt").mkdir()

    assert search_transcripts(tmp_path, compile_pattern("topic")) == [
        Result(tmp_path / "z [12:34].txt", 3),
        Result(tmp_path / "a.txt", 1),
        Result(tmp_path / "b.txt", 1),
    ]


def test_search_missing_directory(tmp_path: Path) -> None:
    assert search_transcripts(tmp_path / "missing", compile_pattern("x")) == []
