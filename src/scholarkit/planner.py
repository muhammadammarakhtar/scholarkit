"""Urgency-weighted spaced study schedule generator for exams and coursework."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field
from typing import Iterable


@dataclass(frozen=True)
class StudySubject:
    """Subject or exam to schedule."""

    name: str
    days_until_exam: int
    difficulty: int = 3
    weight: float = 1.0


@dataclass(frozen=True)
class DailyBlock:
    """Allocated study time and recommended focus mode for one subject on a given day."""

    subject: str
    hours: float
    focus_mode: str


@dataclass(frozen=True)
class StudyDay:
    """A single day's study schedule."""

    day_index: int
    date: str
    total_hours: float
    blocks: list[DailyBlock] = field(default_factory=list)


@dataclass(frozen=True)
class StudyPlan:
    """Complete multi-day study schedule and subject hour totals."""

    daily_hours: float
    horizon_days: int
    totals_by_subject: dict[str, float]
    days: list[StudyDay]


def parse_subject_spec(spec: str) -> StudySubject:
    """Parse ``SUBJECT:DAYS[:DIFFICULTY[:WEIGHT]]`` (e.g. ``Algorithms:10:5`` or ``LinearAlgebra:7:4:1.5``)."""
    parts = [p.strip() for p in spec.split(":")]
    if len(parts) < 2 or len(parts) > 4 or not parts[0]:
        raise ValueError(
            f"Invalid subject spec '{spec}'. Expected 'NAME:DAYS[:DIFFICULTY[:WEIGHT]]' "
            "(e.g. 'Algorithms:10:5')."
        )
    try:
        days = int(parts[1])
        difficulty = int(parts[2]) if len(parts) >= 3 and parts[2] else 3
        weight = float(parts[3]) if len(parts) == 4 and parts[3] else 1.0
    except ValueError as exc:
        raise ValueError(f"Invalid numeric field in subject spec '{spec}'.") from exc

    if days <= 0:
        raise ValueError(f"days_until_exam must be >= 1 in '{spec}'.")
    if not (1 <= difficulty <= 5):
        raise ValueError(f"difficulty must be between 1 and 5 in '{spec}'.")
    if weight <= 0:
        raise ValueError(f"weight must be positive in '{spec}'.")

    return StudySubject(name=parts[0], days_until_exam=days, difficulty=difficulty, weight=weight)


def _focus_label(days_remaining: int) -> str:
    if days_remaining <= 1:
        return "Final Active Recall & Mock Exam"
    if days_remaining <= 3:
        return "Timed Practice Problems & Weak Spots"
    if days_remaining <= 7:
        return "Spaced Practice & Problem Sets"
    return "Core Concepts & Summary Notes"


def generate_study_plan(
    subjects: Iterable[StudySubject],
    daily_hours: float = 4.0,
    horizon_days: int | None = None,
    start_date: dt.date | None = None,
) -> StudyPlan:
    """Create a spaced daily study plan weighted by exam proximity, difficulty, and credit weight."""
    subject_list = list(subjects)
    if not subject_list:
        raise ValueError("At least one subject is required to generate a study plan.")
    if daily_hours <= 0 or daily_hours > 16:
        raise ValueError("daily_hours must be between 0.25 and 16.0.")

    max_days = max(s.days_until_exam for s in subject_list)
    horizon = min(horizon_days, max_days) if horizon_days and horizon_days > 0 else max_days
    base_date = start_date or dt.date.today()

    totals: dict[str, float] = {s.name: 0.0 for s in subject_list}
    schedule_days: list[StudyDay] = []

    for day_offset in range(horizon):
        day_num = day_offset + 1
        active = [s for s in subject_list if s.days_until_exam >= day_num]
        if not active:
            break

        urgencies: list[tuple[StudySubject, float, int]] = []
        for s in active:
            remaining = s.days_until_exam - day_offset
            score = (s.difficulty * s.weight) / (max(1, remaining) ** 0.65)
            urgencies.append((s, score, remaining))

        urgencies.sort(key=lambda item: item[1], reverse=True)
        selected = urgencies[:4]
        total_score = sum(score for _, score, _ in selected)

        quarter_slots = max(1, round(daily_hours * 4))
        raw_slots = [(score / total_score) * quarter_slots for _, score, _ in selected]
        int_slots = [int(x) for x in raw_slots]
        remainder = quarter_slots - sum(int_slots)
        fractional_order = sorted(
            range(len(selected)), key=lambda i: raw_slots[i] - int_slots[i], reverse=True
        )
        for idx in fractional_order[:remainder]:
            int_slots[idx] += 1

        blocks: list[DailyBlock] = []
        for (subj, _, remaining), slots in zip(selected, int_slots):
            if slots <= 0:
                continue
            hours = round(slots * 0.25, 2)
            totals[subj.name] = round(totals[subj.name] + hours, 2)
            blocks.append(
                DailyBlock(
                    subject=subj.name,
                    hours=hours,
                    focus_mode=_focus_label(remaining),
                )
            )

        current_date = (base_date + dt.timedelta(days=day_offset)).isoformat()
        day_total = round(sum(b.hours for b in blocks), 2)
        schedule_days.append(
            StudyDay(day_index=day_num, date=current_date, total_hours=day_total, blocks=blocks)
        )

    return StudyPlan(
        daily_hours=daily_hours,
        horizon_days=len(schedule_days),
        totals_by_subject=totals,
        days=schedule_days,
    )


def format_plan_markdown(plan: StudyPlan) -> str:
    """Render a :class:`StudyPlan` as a clean Markdown summary and schedule table."""
    lines = [
        "# Spaced Study Plan",
        "",
        f"- **Horizon:** {plan.horizon_days} day(s)",
        f"- **Target Daily Study Time:** {plan.daily_hours:g} hour(s)/day",
        "",
        "## Total Hours by Subject",
        "",
        "| Subject | Total Hours |",
        "| :--- | ---: |",
    ]
    for subj, hrs in plan.totals_by_subject.items():
        lines.append(f"| {subj} | {hrs:.2f} h |")

    lines.extend(
        [
            "",
            "## Daily Schedule",
            "",
            "| Day | Date | Subject | Hours | Recommended Focus |",
            "| ---: | :--- | :--- | ---: | :--- |",
        ]
    )
    for day in plan.days:
        for idx, block in enumerate(day.blocks):
            day_col = str(day.day_index) if idx == 0 else ""
            date_col = day.date if idx == 0 else ""
            lines.append(
                f"| {day_col} | {date_col} | {block.subject} | {block.hours:.2f} h | {block.focus_mode} |"
            )
    return "\n".join(lines)


def format_plan_json(plan: StudyPlan) -> str:
    """Serialize a :class:`StudyPlan` as pretty-printed JSON."""
    return json.dumps(asdict(plan), indent=2)
