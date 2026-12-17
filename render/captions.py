"""Captions: group transcript words into short lines and write an ASS subtitle file.

Captions sit at the bottom centre and the hook (the clip's hook_text) at the
top of the reel. Each has a few named looks, picked with
caption_style / hook_style. To change a look, edit CAPTION_STYLES or
HOOK_STYLES below.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# ASS colours are &HAABBGGRR (AA 00 = solid, 80 = half see-through)
YELLOW = "&H0000FFFF"
WHITE = "&H00FFFFFF"
BLACK = "&H00000000"
DARK = "&H00232323"
LIME = "&H0052D6BC"       # Kairos lime #BCD652
SEE_THROUGH = "&H60000000"


@dataclass(frozen=True)
class Look:
    size: int
    text: str             # text colour
    edge: str             # outline colour, or the box colour when box=True
    box: bool = False     # text on a solid box instead of an outline
    edge_size: int = 4    # outline width, or box padding
    shadow: int = 0
    upper: bool = False
    highlight: str | None = None  # captions only: colour of the word being spoken


CAPTION_STYLES = {
    "yellow": Look(76, YELLOW, BLACK),                                      # plain yellow, thin outline
    "box": Look(70, WHITE, SEE_THROUGH, box=True, edge_size=14),             # white on a see-through box
    "karaoke": Look(76, WHITE, BLACK, edge_size=6, upper=True, highlight=LIME),  # spoken word lights up lime
}
HOOK_STYLES = {
    "dark": Look(64, WHITE, DARK, box=True, edge_size=18),                  # white on a dark box
    "lime": Look(64, DARK, LIME, box=True, edge_size=18),                   # dark on a lime box
    "bold": Look(92, WHITE, BLACK, edge_size=7, shadow=4, upper=True),      # big outlined capitals
}
DEFAULT_CAPTION_STYLE = "yellow"
DEFAULT_HOOK_STYLE = "dark"

FONT = "Arial"
MARGIN_BOTTOM = 380       # keeps captions above the phone app's buttons
MARGIN_SIDES = 80
HOOK_MARGIN_TOP = 260     # clear of the phone app's top bar
HOOK_MARGIN_SIDES = 110
HOOK_SECONDS: float | None = None  # None: the hook stays for the whole clip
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
    words: tuple[Word, ...] = ()


def group_words(words: list[Word]) -> list[Phrase]:
    """Split words into short caption lines (about 2-4 words each)."""
    phrases: list[Phrase] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            phrases.append(Phrase(" ".join(w.text for w in current), current[0].start, current[-1].end,
                                  tuple(current)))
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


def _style_line(name: str, look: Look, alignment: int, sides: int, vertical: int) -> str:
    border = 3 if look.box else 1
    return (f"Style: {name},{FONT},{look.size},{look.text},{look.text},{look.edge},{look.edge},"
            f"-1,0,0,0,100,100,0,0,{border},{look.edge_size},{look.shadow},{alignment},"
            f"{sides},{sides},{vertical},1")


def _caption_events(p: Phrase, start: float, end: float, look: Look) -> list[tuple[float, float, str]]:
    """(start, end, text) for one phrase. With a highlight look there is one
    event per word, the spoken word in the highlight colour."""
    case = str.upper if look.upper else str
    if not look.highlight or not p.words:
        text = case(_clean(p.text))
        return [(start, end, text)] if text else []
    words = [case(_clean(w.text)) for w in p.words]
    events = []
    for j, w in enumerate(p.words):
        s = start if j == 0 else max(w.start, start)
        e = end if j == len(p.words) - 1 else min(p.words[j + 1].start, end)
        if e <= s or not words[j]:
            continue
        parts = [f"{{\\c&H{look.highlight[-6:]}&}}{t}{{\\r}}" if k == j else t for k, t in enumerate(words) if t]
        events.append((s, e, " ".join(parts)))
    return events


def _hook_end(duration: float) -> float:
    return duration if HOOK_SECONDS is None else min(HOOK_SECONDS, duration)


def build_ass(phrases: list[Phrase], clip_start: float, clip_end: float,
              hook: str | None = None, caption_style: str = DEFAULT_CAPTION_STYLE,
              hook_style: str = DEFAULT_HOOK_STYLE) -> str | None:
    """ASS file text for one clip, times shifted so the clip starts at 0.
    `hook` is shown at the top, for the whole clip or the first HOOK_SECONDS.
    Returns None when there is no hook and no caption falls inside the clip."""
    if caption_style not in CAPTION_STYLES:
        raise ValueError(f"unknown caption style {caption_style!r}; pick one of {', '.join(CAPTION_STYLES)}")
    if hook_style not in HOOK_STYLES:
        raise ValueError(f"unknown hook style {hook_style!r}; pick one of {', '.join(HOOK_STYLES)}")
    cap, hk = CAPTION_STYLES[caption_style], HOOK_STYLES[hook_style]

    events = []
    hook_text = _clean(hook or "")
    if hook_text:
        hook_text = hook_text.upper() if hk.upper else hook_text
        events.append(
            f"Dialogue: 1,{_ts(0)},{_ts(_hook_end(clip_end - clip_start))},Hook,,0,0,0,,"
            f"{{\\fad({HOOK_FADE_MS},{HOOK_FADE_MS})}}{hook_text}"
        )
    for i, p in enumerate(phrases):
        start, end = max(p.start, clip_start), min(p.end, clip_end)
        if end <= start:
            continue
        nxt = phrases[i + 1].start if i + 1 < len(phrases) else clip_end
        end = min(end + HOLD, max(nxt, end), clip_end)
        for s, e, text in _caption_events(p, start, end, cap):
            events.append(f"Dialogue: 0,{_ts(s - clip_start)},{_ts(e - clip_start)},Cap,,0,0,0,,{text}")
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
{_style_line("Cap", cap, 2, MARGIN_SIDES, MARGIN_BOTTOM)}
{_style_line("Hook", hk, 8, HOOK_MARGIN_SIDES, HOOK_MARGIN_TOP)}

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
