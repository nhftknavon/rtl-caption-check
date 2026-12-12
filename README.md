# RTL Caption Check

A small, local command-line tool for checking UTF-8 SubRip (`.srt`) subtitles
before export. It is intended for Hebrew and mixed Hebrew/English captions,
and also works with other languages.

It reports broken structure, invalid timestamps, overlaps, duplicate cue
numbers, long lines, non-NFC text and bidirectional formatting controls.
Its separate normalization command writes a **new file**, preserving dialogue
order and timing. It never overwrites an existing file.

This is an initial alpha release. It has no runtime dependencies, API keys,
telemetry or network requests. Example subtitles are fictional.

## Run from the source folder

Python 3.9 or later is required. From this repository's root:

```sh
PYTHONPATH=src python3 -m rtl_caption_check check examples/hebrew-english.srt
PYTHONPATH=src python3 -m rtl_caption_check check examples/overlap.srt --json
```

The first command passes; the second reports overlapping captions and exits 1.
No installation or internet connection is needed for these commands.

For a normal installed command, use a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
rtl-caption-check check examples/hebrew-english.srt
```

Installation may download build tooling. On Windows, activate the environment
with `.venv\Scripts\activate`; for source-only runs set `PYTHONPATH` to `src`
in your shell. The tool itself uses only the standard library.

## Check a file

```sh
rtl-caption-check check captions.srt
rtl-caption-check check captions.srt --json
rtl-caption-check check captions.srt --max-line-length 50
```

The default line length threshold is 42 Unicode code points, a configurable
review aid rather than a platform's publishing requirement. Line numbers in
the report refer to the input file. Reports may contain subtitle text or
file paths; review them before sharing publicly.

Exit status:

| Code | Meaning |
| --- | --- |
| `0` | Check is clean, or normalization succeeded. |
| `1` | Check found warnings or errors. |
| `2` | Input, encoding, command-line or output-write failure. |

`--json` returns the input `path`, number of parsed `cues`, a `findings` list
and `summary` containing `errors` and `warnings`. Each finding has `code`,
`severity`, `message`, `line` and `cue_index`. JSON is useful for a build step
or an editor integration. The checker does not modify the file.

## Normalize explicitly

```sh
rtl-caption-check normalize captions.srt --output captions.normalized.srt
rtl-caption-check normalize captions.srt --output captions.review.srt --strip-bidi-controls
rtl-caption-check check captions.review.srt
```

Normalization uses LF newlines and Unicode NFC. The optional flag removes
only the embedding/override controls `U+202A` through `U+202E`. By default they
are preserved and reported for review. Directional marks such as LRM/RLM and
isolate controls are preserved, including when this flag is set.

This distinction matters: removing direction controls can change how a player
renders mixed-language text. Preview the result in the player you will use.
The tool does not reverse Hebrew, move punctuation, translate, wrap lines,
guess legacy encodings or alter timestamps. NFC may change the code-point
representation of canonically equivalent text, including combining marks.

## Limits

- This release accepts strict UTF-8 SRT, with an optional UTF-8 byte-order mark.
  It does not accept Windows-1255, WebVTT or ASS/SSA.
- Conventional numeric cue indices and `HH:MM:SS,mmm --> HH:MM:SS,mmm`
  timestamps are expected. Player-specific timing extensions are unsupported.
- Overlapping captions can be intentional; an overlap is a review finding,
  not an instruction to remove dialogue.
- Normalization is a text transform, not repair of malformed SRT structure.
  Run `check` on the output before use.
- The tool does not inspect audio or video. It cannot confirm transcription
  completeness, synchronization to speech, font support or visual rendering.
- File paths and subtitle text stay on the local machine when the CLI runs.
  CI and third-party integrations have their own data handling.

## Development

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Tests cover mixed-language text, normalization, malformed SRT, timing issues,
JSON output, invalid UTF-8 and refusal to overwrite files. The CI configuration
targets Python 3.9, 3.11 and 3.13; a committed workflow is not proof that a
remote run has completed.

See [CONTRIBUTING.md](CONTRIBUTING.md) for reporting bugs and sending changes.

## License

MIT. See [LICENSE](LICENSE).
