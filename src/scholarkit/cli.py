"""Command-line interface for scholarkit."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path
from typing import Sequence

from scholarkit import __version__
from scholarkit.citations import append_to_bib_file, format_citation, resolve_identifier
from scholarkit.gpa import (
    calculate_gpa,
    load_courses_csv,
    parse_course_spec,
    required_average_for_target,
)
from scholarkit.planner import (
    format_plan_json,
    format_plan_markdown,
    generate_study_plan,
    parse_subject_spec,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scholarkit",
        description="Academic toolkit for DOI/arXiv citations, GPA/CGPA calculation, and spaced study planning.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- cite ---
    cite_p = subparsers.add_parser(
        "cite",
        help="Resolve DOIs or arXiv IDs and format citations (BibTeX, APA, IEEE, MLA, JSON).",
    )
    cite_p.add_argument(
        "identifiers",
        nargs="+",
        help="One or more DOIs (e.g. 10.1038/nature14539) or arXiv IDs (e.g. 1706.03762).",
    )
    cite_p.add_argument(
        "-f",
        "--format",
        choices=("bibtex", "apa", "ieee", "mla", "json"),
        default="bibtex",
        help="Citation output style (default: bibtex).",
    )
    cite_p.add_argument(
        "-s",
        "--save",
        type=Path,
        help="Append BibTeX entries to a .bib file (skips duplicate citation keys).",
    )

    # --- gpa ---
    gpa_p = subparsers.add_parser(
        "gpa",
        help="Calculate term GPA, cumulative CGPA (4.0 or 10.0 scale), and target grade forecasts.",
    )
    gpa_p.add_argument(
        "courses",
        nargs="*",
        help="Course entries formatted as NAME:CREDITS:GRADE (e.g. CS101:4:A Math:3:9).",
    )
    gpa_p.add_argument(
        "--csv",
        type=Path,
        help="Load courses from a CSV file with columns name,credits,grade.",
    )
    gpa_p.add_argument(
        "--scale",
        type=float,
        default=4.0,
        help="Grading scale maximum, e.g. 4.0 or 10.0 (default: 4.0).",
    )
    gpa_p.add_argument("--prior-gpa", type=float, default=None, help="Prior cumulative GPA/CGPA.")
    gpa_p.add_argument(
        "--prior-credits", type=float, default=0.0, help="Prior completed credit hours."
    )
    gpa_p.add_argument(
        "--target",
        type=float,
        default=None,
        help="Target cumulative GPA/CGPA to forecast over --remaining-credits.",
    )
    gpa_p.add_argument(
        "--remaining-credits",
        type=float,
        default=None,
        help="Remaining future credits used with --target.",
    )

    # --- plan ---
    plan_p = subparsers.add_parser(
        "plan",
        help="Generate an urgency-weighted spaced study schedule for upcoming exams.",
    )
    plan_p.add_argument(
        "subjects",
        nargs="+",
        help="Subjects formatted as NAME:DAYS[:DIFFICULTY[:WEIGHT]] (e.g. Algorithms:10:5 OS:7:4).",
    )
    plan_p.add_argument(
        "--hours",
        type=float,
        default=4.0,
        help="Available daily study hours (default: 4.0).",
    )
    plan_p.add_argument(
        "--horizon",
        type=int,
        default=None,
        help="Optional cap on number of days to display.",
    )
    plan_p.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="Schedule start date in YYYY-MM-DD format (defaults to today).",
    )
    plan_p.add_argument(
        "-f",
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    plan_p.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Optional path to save the generated study plan.",
    )

    return parser


def _cmd_cite(args: argparse.Namespace) -> int:
    outputs: list[str] = []
    for raw_id in args.identifiers:
        work = resolve_identifier(raw_id)
        outputs.append(format_citation(work, style=args.format))
        if args.save:
            bib_entry = format_citation(work, style="bibtex")
            added = append_to_bib_file(args.save, bib_entry)
            status = "Saved" if added else "Skipped duplicate"
            print(f"[{status}] {work.citation_key} -> {args.save}", file=sys.stderr)

    print("\n\n".join(outputs))
    return 0


def _cmd_gpa(args: argparse.Namespace) -> int:
    courses = []
    if args.csv:
        courses.extend(load_courses_csv(args.csv))
    for spec in args.courses:
        courses.append(parse_course_spec(spec))

    if not courses:
        raise ValueError("Provide at least one course argument or --csv <file>.")

    result = calculate_gpa(
        courses,
        scale=args.scale,
        prior_gpa=args.prior_gpa,
        prior_credits=args.prior_credits,
    )

    label = "SGPA" if abs(args.scale - 10.0) < 1e-6 else "Term GPA"
    cum_label = "CGPA" if abs(args.scale - 10.0) < 1e-6 else "Cumulative GPA"
    print(f"Scale           : {result.scale:g}")
    print(f"Term Credits    : {result.term_credits:g}")
    print(f"{label:<16}: {result.term_gpa:.2f} / {result.scale:g}")
    if args.prior_gpa is not None and args.prior_credits > 0:
        print(f"Total Credits   : {result.cumulative_credits:g}")
        print(f"{cum_label:<16}: {result.cumulative_gpa:.2f} / {result.scale:g}")

    if args.target is not None:
        if args.remaining_credits is None:
            raise ValueError("--remaining-credits is required when --target is set.")
        forecast = required_average_for_target(
            current_gpa=result.cumulative_gpa,
            current_credits=result.cumulative_credits,
            remaining_credits=args.remaining_credits,
            target_gpa=args.target,
            scale=args.scale,
        )
        verdict = "Achievable" if forecast.achievable else f"Exceeds {args.scale:g} scale cap"
        print(
            f"Target Forecast : Need {forecast.required_average:.2f} avg across "
            f"{forecast.remaining_credits:g} remaining credits to hit {forecast.target_gpa:.2f} ({verdict})"
        )
    return 0


def _cmd_plan(args: argparse.Namespace) -> int:
    subjects = [parse_subject_spec(s) for s in args.subjects]
    start = dt.date.fromisoformat(args.start_date) if args.start_date else None
    plan = generate_study_plan(
        subjects,
        daily_hours=args.hours,
        horizon_days=args.horizon,
        start_date=start,
    )
    rendered = format_plan_json(plan) if args.format == "json" else format_plan_markdown(plan)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Saved study plan to {args.output}", file=sys.stderr)
    print(rendered)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "cite":
            return _cmd_cite(args)
        if args.command == "gpa":
            return _cmd_gpa(args)
        if args.command == "plan":
            return _cmd_plan(args)
    except (ValueError, LookupError, ConnectionError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
