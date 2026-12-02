"""GPA / CGPA calculator and target grade-point predictor (4.0 and 10.0 scales)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

SCALE_4_0: dict[str, float] = {
    "A+": 4.0,
    "A": 4.0,
    "A-": 3.7,
    "B+": 3.3,
    "B": 3.0,
    "B-": 2.7,
    "C+": 2.3,
    "C": 2.0,
    "C-": 1.7,
    "D+": 1.3,
    "D": 1.0,
    "D-": 0.7,
    "F": 0.0,
}

SCALE_10_0: dict[str, float] = {
    "O": 10.0,
    "S": 10.0,
    "A+": 9.0,
    "A": 8.0,
    "B+": 7.0,
    "B": 6.0,
    "C": 5.0,
    "P": 4.0,
    "D": 4.0,
    "F": 0.0,
}


@dataclass(frozen=True)
class Course:
    """Represents a single graded course."""

    name: str
    credits: float
    grade: str


@dataclass(frozen=True)
class GPAResult:
    """Computed term and cumulative GPA metrics."""

    scale: float
    term_credits: float
    term_quality_points: float
    term_gpa: float
    cumulative_credits: float
    cumulative_gpa: float


@dataclass(frozen=True)
class TargetForecast:
    """Required average grade points over future credits to reach a target GPA."""

    target_gpa: float
    remaining_credits: float
    required_average: float
    scale: float
    achievable: bool


def grade_to_points(grade: str, scale: float = 4.0) -> float:
    """Convert a letter grade or numeric score into grade points on *scale*."""
    token = grade.strip().upper()
    if not token:
        raise ValueError("Grade cannot be empty.")

    try:
        numeric = float(token)
    except ValueError:
        numeric = None

    if numeric is not None:
        if 0.0 <= numeric <= scale:
            return numeric
        raise ValueError(f"Numeric grade {numeric} is outside the 0.0-{scale} scale.")

    mapping = SCALE_10_0 if abs(scale - 10.0) < 1e-6 else SCALE_4_0
    if token in mapping:
        pts = mapping[token]
        if pts <= scale:
            return pts

    valid_letters = ", ".join(mapping.keys())
    raise ValueError(
        f"Unrecognized grade '{grade}' for {scale:.1f} scale. "
        f"Use a number in [0, {scale:g}] or one of: {valid_letters}."
    )


def parse_course_spec(spec: str) -> Course:
    """Parse ``NAME:CREDITS:GRADE`` (e.g. ``CS101:4:A`` or ``Math:3:9``) into a :class:`Course`."""
    parts = [p.strip() for p in spec.split(":")]
    if len(parts) != 3 or not parts[0]:
        raise ValueError(
            f"Invalid course format '{spec}'. Expected 'NAME:CREDITS:GRADE' (e.g. 'CS101:4:A')."
        )
    try:
        credits = float(parts[1])
    except ValueError as exc:
        raise ValueError(f"Invalid credit value '{parts[1]}' in '{spec}'.") from exc
    if credits <= 0:
        raise ValueError(f"Course credits must be positive in '{spec}'.")
    return Course(name=parts[0], credits=credits, grade=parts[2])


def load_courses_csv(csv_path: Path | str) -> list[Course]:
    """Load courses from a CSV file with columns ``name,credits,grade`` (or ``course,credits,grade``)."""
    path = Path(csv_path)
    courses: list[Course] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for idx, row in enumerate(reader, start=2):
            normalized = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            name = normalized.get("name") or normalized.get("course") or f"Course {idx - 1}"
            credits_raw = normalized.get("credits") or normalized.get("credit") or ""
            grade = normalized.get("grade") or ""
            if not credits_raw and not grade:
                continue
            courses.append(parse_course_spec(f"{name}:{credits_raw}:{grade}"))
    if not courses:
        raise ValueError(f"No valid course rows found in '{path}'.")
    return courses


def calculate_gpa(
    courses: Iterable[Course],
    scale: float = 4.0,
    prior_gpa: float | None = None,
    prior_credits: float = 0.0,
) -> GPAResult:
    """Compute term GPA and cumulative GPA/CGPA."""
    if scale <= 0:
        raise ValueError("Scale must be positive (e.g. 4.0 or 10.0).")
    course_list = list(courses)
    if not course_list:
        raise ValueError("At least one course is required to calculate GPA.")

    term_credits = 0.0
    term_qp = 0.0
    for course in course_list:
        if course.credits <= 0:
            raise ValueError(f"Credits for '{course.name}' must be positive.")
        pts = grade_to_points(course.grade, scale=scale)
        term_credits += course.credits
        term_qp += course.credits * pts

    term_gpa = term_qp / term_credits

    if prior_gpa is not None and prior_credits > 0:
        if not (0.0 <= prior_gpa <= scale):
            raise ValueError(f"Prior GPA {prior_gpa} must be between 0.0 and {scale}.")
        cum_credits = prior_credits + term_credits
        cum_qp = (prior_gpa * prior_credits) + term_qp
        cum_gpa = cum_qp / cum_credits
    else:
        cum_credits = term_credits
        cum_gpa = term_gpa

    return GPAResult(
        scale=scale,
        term_credits=round(term_credits, 2),
        term_quality_points=round(term_qp, 4),
        term_gpa=round(term_gpa, 4),
        cumulative_credits=round(cum_credits, 2),
        cumulative_gpa=round(cum_gpa, 4),
    )


def required_average_for_target(
    current_gpa: float,
    current_credits: float,
    remaining_credits: float,
    target_gpa: float,
    scale: float = 4.0,
) -> TargetForecast:
    """Calculate the average grade points needed over *remaining_credits* to hit *target_gpa*."""
    if remaining_credits <= 0:
        raise ValueError("Remaining credits must be positive.")
    if current_credits < 0:
        raise ValueError("Current credits cannot be negative.")
    if not (0.0 <= target_gpa <= scale):
        raise ValueError(f"Target GPA {target_gpa} must be between 0.0 and {scale}.")

    total_credits = current_credits + remaining_credits
    needed_points = (target_gpa * total_credits) - (current_gpa * current_credits)
    req_avg = max(0.0, needed_points / remaining_credits)
    return TargetForecast(
        target_gpa=target_gpa,
        remaining_credits=round(remaining_credits, 2),
        required_average=round(req_avg, 4),
        scale=scale,
        achievable=req_avg <= scale + 1e-9,
    )
