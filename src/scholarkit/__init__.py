"""scholarkit: Zero-dependency academic citation, GPA/CGPA, and study planning toolkit."""

from scholarkit.citations import (
    Author,
    WorkMetadata,
    append_to_bib_file,
    format_citation,
    resolve_identifier,
)
from scholarkit.gpa import (
    Course,
    GPAResult,
    TargetForecast,
    calculate_gpa,
    parse_course_spec,
    required_average_for_target,
)
from scholarkit.planner import (
    DailyBlock,
    StudyDay,
    StudyPlan,
    StudySubject,
    format_plan_markdown,
    generate_study_plan,
    parse_subject_spec,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Author",
    "WorkMetadata",
    "resolve_identifier",
    "format_citation",
    "append_to_bib_file",
    "Course",
    "GPAResult",
    "TargetForecast",
    "parse_course_spec",
    "calculate_gpa",
    "required_average_for_target",
    "StudySubject",
    "DailyBlock",
    "StudyDay",
    "StudyPlan",
    "parse_subject_spec",
    "generate_study_plan",
    "format_plan_markdown",
]
