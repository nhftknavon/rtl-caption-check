"""Pure, dependency-free SubRip checks. No caption text is rewritten by checks."""

from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata


# Embedding/override controls and their terminator. Directional marks (LRM/RLM)
# and isolates have legitimate uses in mixed RTL text and are preserved.
BIDI_CONTROLS = frozenset(chr(number) for number in range(0x202A, 0x202F))
_TIMESTAMP = re.compile(
    r"^\s*([0-9]{2,}):([0-9]{2}):([0-9]{2}),([0-9]{3})"
    r"\s+-->\s+"
    r"([0-9]{2,}):([0-9]{2}):([0-9]{2}),([0-9]{3})\s*$"
)
# Recovery recognizes two numeric clocks around an arrow, including malformed
# precision or decimal separators. Validation still requires strict SRT syntax.
# Anchoring the complete line avoids treating ordinary arrow text as a header.
_CLOCK_CANDIDATE = r"[0-9]+:[0-9]+:[0-9]+(?:[,.][0-9]+)?"
_TIMESTAMP_CANDIDATE = re.compile(
    rf"^\s*{_CLOCK_CANDIDATE}\s*-->\s*{_CLOCK_CANDIDATE}\s*$"
)
_INDEX = re.compile(r"^[0-9]+$")


@dataclass(frozen=True)
class Finding:
    """One finding; line numbers are one-based in the original file."""

    code: str
    severity: str
    message: str
    line: int
    cue_index: int | None = None


@dataclass(frozen=True)
class Cue:
    """A structurally parseable subtitle, with timestamps in milliseconds."""

    index: int
    start_ms: int
    end_ms: int
    text: str
    line: int


@dataclass(frozen=True)
class Report:
    """Check results in deterministic source-line order."""

    cues: tuple[Cue, ...]
    findings: tuple[Finding, ...]

    @property
    def error_count(self) -> int:
        return sum(finding.severity == "error" for finding in self.findings)

    @property
    def warning_count(self) -> int:
        return sum(finding.severity == "warning" for finding in self.findings)


def _lines(text: str) -> list[str]:
    # Do not use splitlines(): Unicode line separators can be caption content.
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _milliseconds(parts: tuple[str, ...]) -> int | None:
    try:
        hours, minutes, seconds, milliseconds = map(int, parts)
    except ValueError:
        return None
    if minutes > 59 or seconds > 59:
        return None
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + milliseconds


def _times(line: str) -> tuple[int, int] | None:
    match = _TIMESTAMP.fullmatch(line)
    if match is None:
        return None
    groups = match.groups()
    start = _milliseconds(groups[:4])
    end = _milliseconds(groups[4:])
    return None if start is None or end is None else (start, end)


def _blocks(lines: list[str]) -> list[list[tuple[int, str]]]:
    blocks: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    for number, line in enumerate(lines, start=1):
        if line.strip():
            current.append((number, line))
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def check_srt(text: str, max_line_length: int = 42) -> Report:
    """Check strict SRT structure, timing and text without changing the input.

    ``max_line_length`` counts Unicode code points, not rendered glyphs or HTML
    display width. A positive limit is required. Empty or malformed files yield
    findings rather than exceptions; only invalid configuration raises ValueError.
    """
    if not isinstance(max_line_length, int) or isinstance(max_line_length, bool) or max_line_length < 1:
        raise ValueError("max_line_length must be a positive integer")

    lines = _lines(text)
    blocks = _blocks(lines)
    findings: list[Finding] = []
    cues: list[Cue] = []
    seen_indices: set[int] = set()
    if not blocks:
        return Report((), (Finding("EMPTY_FILE", "error", "No subtitle cues found.", 1),))

    # Recover cue boundaries omitted between otherwise recognizable entries.
    # Requiring an index followed by a timestamp-shaped line avoids splitting
    # ordinary text. Range validation belongs to the parser below: otherwise an
    # invalid timestamp could disappear into the previous cue's caption text.
    recovered: list[list[tuple[int, str]]] = []
    for block in blocks:
        start = 0
        for position in range(2, len(block) - 1):
            if _INDEX.fullmatch(block[position][1].strip()) and _TIMESTAMP_CANDIDATE.fullmatch(block[position + 1][1]):
                recovered.append(block[start:position])
                start = position
                findings.append(Finding("MISSING_SEPARATOR", "error", "A blank line is required before this cue.", block[position][0]))
        recovered.append(block[start:])

    for block in recovered:
        first_line, raw_index = block[0]
        index: int | None = None
        if _INDEX.fullmatch(raw_index.strip()):
            # Python protects extremely long decimal conversions. Such input
            # should produce a finding, not an unhandled interpreter error.
            try:
                index = int(raw_index.strip())
            except ValueError:
                pass
        if index is None or index < 1:
            findings.append(Finding("INVALID_INDEX", "error", "Cue index must be a positive decimal integer.", first_line))
            index = None
        elif index in seen_indices:
            findings.append(Finding("DUPLICATE_INDEX", "error", f"Cue index {index} occurs more than once.", first_line, index))
        else:
            seen_indices.add(index)

        timing = _times(block[1][1]) if len(block) > 1 else None
        if timing is None:
            findings.append(Finding("INVALID_TIMESTAMP", "error", "Expected HH:MM:SS,mmm --> HH:MM:SS,mmm with minutes and seconds from 00 to 59.", block[1][0] if len(block) > 1 else first_line, index))
        elif timing[1] <= timing[0]:
            findings.append(Finding("INVALID_DURATION", "error", "Cue end must be later than its start.", block[1][0], index))

        caption_lines = block[2:]
        if not caption_lines:
            findings.append(Finding("EMPTY_TEXT", "error", "Cue has no caption text.", block[-1][0], index))
        for number, caption in caption_lines:
            if len(caption) > max_line_length:
                findings.append(Finding("LINE_TOO_LONG", "warning", f"Line has {len(caption)} Unicode code points; configured limit is {max_line_length}.", number, index))
            controls = sorted({f"U+{ord(character):04X}" for character in caption if character in BIDI_CONTROLS})
            if controls:
                findings.append(Finding("BIDI_CONTROL", "warning", f"Embedding or override bidi controls present: {', '.join(controls)}.", number, index))
            if unicodedata.normalize("NFC", caption) != caption:
                findings.append(Finding("NON_NFC", "warning", "Caption text is not in Unicode NFC form.", number, index))

        if index is not None and timing is not None:
            cues.append(Cue(index, *timing, "\n".join(caption for _, caption in caption_lines), first_line))

    # Sweep all valid intervals, including out-of-order cues and nested overlaps.
    furthest: Cue | None = None
    for cue in sorted((cue for cue in cues if cue.end_ms > cue.start_ms), key=lambda item: (item.start_ms, item.line)):
        if furthest is not None and cue.start_ms < furthest.end_ms:
            findings.append(Finding("OVERLAP", "error", f"Cue overlaps cue {furthest.index} at line {furthest.line}.", cue.line + 1, cue.index))
        if furthest is None or cue.end_ms > furthest.end_ms:
            furthest = cue

    findings.sort(key=lambda finding: (finding.line, finding.code, finding.message))
    return Report(tuple(cues), tuple(findings))


def normalize_srt(text: str, strip_bidi_controls: bool = False) -> str:
    """Return LF newlines and NFC text, optionally removing U+202A..U+202E.

    No words, punctuation, timings, cue order or blank lines are intentionally
    changed. An initial UTF-8 BOM is removed. RLM/LRM and isolate controls remain.
    This is text normalization; it does not repair malformed SRT or overlaps.
    """
    normalized = unicodedata.normalize("NFC", "\n".join(_lines(text)))
    if strip_bidi_controls:
        normalized = "".join(character for character in normalized if character not in BIDI_CONTROLS)
    return normalized
