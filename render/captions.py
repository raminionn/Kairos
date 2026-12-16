"""Captions: group transcript words into short lines and write an ASS subtitle file.

The caption style is plain yellow text, bottom centre, with a thin black
outline so it stays readable on bright pictures. The hook is bold white text
on a dark box at the top for the first few seconds. To change the look,
edit the constants below.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# --- style (ASS colours are &HAABBGGRR, so yellow is 00 00 FF FF) ---
FONT = "Arial"
FONT_SIZE = 76
YELLOW = "&H0000FFFF"
OUTLINE_COLOUR = "&H00000000"
OUTLINE_SIZE = 4          # set to 0 for no outline
MARGIN_BOTTOM = 380       # keeps text above the phone app's buttons
MARGIN_SIDES = 80

# --- hook (the clip's hook_text, shown at the start) ---
HOOK_FONT_SIZE = 64
HOOK_TEXT = "&H00FFFFFF"  # white
HOOK_BOX = "&H00232323"   # near black
HOOK_PADDING = 18         # box padding around the text
HOOK_MARGIN_TOP = 260     # clear of the phone app's top bar
HOOK_MARGIN_SIDES = 110
HOOK_SECONDS = 3.0
HOOK_FADE_MS = 200

# --- grouping ---
MAX_WORDS = 4
MAX_CHARS = 28
MAX_GAP = 0.8             # seconds of silence that starts a new line
HOLD = 0.2                # keep a line on screen this long after its last word


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds in the SOURCE video
    end: float


@dataclass(frozen=True)
class Phrase:
    text: str
    start: float
    end: float


def group_words(words: list[Word]) -> list[Phrase]:
    """Split words into short caption lines (about 2-4 words each)."""
    phrases: list[Phrase] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            phrases.append(Phrase(" ".join(w.text for w in current), current[0].start, current[-1].end))
            current.clear()

    for w in sorted((w for w in words if w.text.strip()), key=lambda w: w.start):
        if current:
            too_long = len(" ".join(x.text for x in [*current, w])) > MAX_CHARS
            gap = w.start - current[-1].end
            sentence_end = current[-1].text.rstrip().endswith((".", "?", "!"))
            if len(current) >= MAX_WORDS or too_long or gap > MAX_GAP or sentence_end:
                flush()
        current.append(Word(w.text.strip(), w.start, w.end))
    flush()
    return phrases


def _ts(seconds: float) -> str:
    cs = round(max(seconds, 0) * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _clean(text: str) -> str:
    # braces and backslashes are ASS control characters
    for ch in "{}\\":
        text = text.replace(ch, "")
    return " ".join(text.split())


def build_ass(phrases: list[Phrase], clip_start: float, clip_end: float,
              hook: str | None = None) -> str | None:
    """ASS file text for one clip, times shifted so the clip starts at 0.
    `hook` is shown at the top for the first HOOK_SECONDS.
    Returns None when there is no hook and no caption falls inside the clip."""
    events = []
    hook_text = _clean(hook or "")
    if hook_text:
        events.append(
            f"Dialogue: 1,{_ts(0)},{_ts(min(HOOK_SECONDS, clip_end - clip_start))},Hook,,0,0,0,,"
            f"{{\\fad({HOOK_FADE_MS},{HOOK_FADE_MS})}}{hook_text}"
        )
    for i, p in enumerate(phrases):
        start, end = max(p.start, clip_start), min(p.end, clip_end)
        if end <= start:
            continue
        nxt = phrases[i + 1].start if i + 1 < len(phrases) else clip_end
        end = min(end + HOLD, max(nxt, end), clip_end)
        text = _clean(p.text)
        if text:
            events.append(
                f"Dialogue: 0,{_ts(start - clip_start)},{_ts(end - clip_start)},Cap,,0,0,0,,{text}"
            )
    if not events:
        return None

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},{FONT_SIZE},{YELLOW},{YELLOW},{OUTLINE_COLOUR},{OUTLINE_COLOUR},-1,0,0,0,100,100,0,0,1,{OUTLINE_SIZE},0,2,{MARGIN_SIDES},{MARGIN_SIDES},{MARGIN_BOTTOM},1
Style: Hook,{FONT},{HOOK_FONT_SIZE},{HOOK_TEXT},{HOOK_TEXT},{HOOK_BOX},{HOOK_BOX},-1,0,0,0,100,100,0,0,3,{HOOK_PADDING},0,8,{HOOK_MARGIN_SIDES},{HOOK_MARGIN_SIDES},{HOOK_MARGIN_TOP},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    return header + "\n".join(events) + "\n"


class CaptionsError(ValueError):
    """understanding.json is missing or unreadable."""


def load_words(path: str | Path) -> list[Word]:
    """Read the word timings from understanding.json: {"words": [{"w", "start", "end"}]}.
    Entries that are incomplete are skipped; a video with no speech gives an empty list."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CaptionsError(f"understanding file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise CaptionsError(f"{path} is not valid JSON: {exc}") from exc

    raw = data.get("words") if isinstance(data, dict) else None
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise CaptionsError(f"{path}: 'words' must be a list")

    words: list[Word] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text = item.get("w", item.get("word"))
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if isinstance(text, str) and text.strip() and end >= start:
            words.append(Word(text.strip(), start, end))
    return words
