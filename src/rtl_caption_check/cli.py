"""Command-line entry point. All processing stays on the local machine."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from . import __version__
from .core import check_srt, normalize_srt


def _positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a positive integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rtl-caption-check", description="Check and conservatively normalize UTF-8 SRT subtitles, including RTL text.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Report subtitle issues without changing files.")
    check.add_argument("input", type=Path, help="UTF-8 SRT file")
    check.add_argument("--json", action="store_true", help="Write one deterministic JSON report to stdout.")
    check.add_argument("--max-line-length", type=_positive_integer, default=42, metavar="N", help="Unicode code points per caption line (default: 42)")
    normalize = commands.add_parser("normalize", help="Save LF and NFC text to a new file; never overwrite.")
    normalize.add_argument("input", type=Path, help="UTF-8 SRT file")
    normalize.add_argument("--output", type=Path, required=True, help="New output file; its parent directory must exist.")
    normalize.add_argument("--strip-bidi-controls", action="store_true", help="Also remove embedding/override controls U+202A..U+202E; keep RLM/LRM and isolates.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI: 0 clean/success, 1 findings, 2 usage/read/write failure."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        # Decode explicitly rather than locale-dependent defaults; newline bytes
        # remain intact until the normalizer handles them deliberately.
        text = args.input.read_bytes().decode("utf-8-sig", errors="strict")
        if args.command == "check":
            report = check_srt(text, max_line_length=args.max_line_length)
            if args.json:
                payload = {
                    "path": str(args.input),
                    "cues": len(report.cues),
                    "findings": [asdict(finding) for finding in report.findings],
                    "summary": {"errors": report.error_count, "warnings": report.warning_count},
                }
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                for finding in report.findings:
                    cue = f" (cue {finding.cue_index})" if finding.cue_index is not None else ""
                    print(f"{args.input}:{finding.line}: {finding.severity} {finding.code}{cue}: {finding.message}")
                print(f"{len(report.cues)} cues; {report.error_count} errors; {report.warning_count} warnings.")
            return 1 if report.findings else 0

        if args.input.resolve() == args.output.resolve():
            raise ValueError("output must be different from the input file")
        normalized = normalize_srt(text, strip_bidi_controls=args.strip_bidi_controls)
        # Atomic exclusive creation rejects files, symlinks and race-created paths.
        # No existing destination can be replaced, even with an explicit flag.
        with args.output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(normalized)
        print(f"Saved normalized subtitles to {args.output}")
        return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(f"rtl-caption-check: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
