# ScholarKit

[![Release](https://img.shields.io/github/v/release/muhammadammarakhtar/scholarkit)](https://github.com/muhammadammarakhtar/scholarkit/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)

**ScholarKit** (`scholarkit`) is a lightweight, **zero-dependency** Python CLI and library built for students, researchers, and academic writers. It streamlines three everyday academic workflows straight from the terminal or Python scripts:

1. **Instant Citations (`scholarkit cite`)** — Resolve any **DOI** or **arXiv ID** via Crossref and the arXiv API into clean **BibTeX**, **APA 7th**, **IEEE**, **MLA 9th**, or **JSON**, and append entries directly to `.bib` files with automatic duplicate-key detection.
2. **GPA / CGPA Calculator & Forecaster (`scholarkit gpa`)** — Supports both **4.0 GPA** and **10.0 SGPA/CGPA** scales, CSV transcripts, cumulative credit rollups, and target-GPA forecasting across remaining credits.
3. **Spaced Study Planner (`scholarkit plan`)** — Generates urgency-weighted daily exam preparation schedules in Markdown or JSON based on exam countdowns, subject difficulty, and credit weight.

---

## Installation

Clone and install from source (Python 3.10+ required, zero third-party runtime dependencies):

```bash
git clone https://github.com/muhammadammarakhtar/scholarkit.git
cd scholarkit
pip install -e .
```

---

## Quickstart CLI Usage

### 1. Generate Citations from DOIs & arXiv Preprints

```bash
# Output BibTeX for an arXiv paper and append to references.bib
scholarkit cite 1706.03762 --save references.bib

# Output APA 7th or IEEE citations from a DOI
scholarkit cite 10.1038/nature14539 --format apa
scholarkit cite https://doi.org/10.1038/nature14539 --format ieee
```

### 2. Calculate GPA / SGPA / CGPA & Forecast Target Grades

```bash
# 10.0 SGPA/CGPA scale + forecast average needed over 20 remaining credits to reach 8.5 CGPA
scholarkit gpa --scale 10 DSA:4:O DBMS:3:A+ OS:3:8.5 \
  --prior-gpa 8.1 --prior-credits 40 \
  --target 8.5 --remaining-credits 20

# 4.0 US GPA scale from CLI or CSV file (columns: name,credits,grade)
scholarkit gpa CS101:4:A MATH201:3:B+ PHYS102:4:A-
scholarkit gpa --csv transcript.csv --scale 4.0
```

### 3. Generate a Spaced Exam Study Schedule

Format subjects as `NAME:DAYS_UNTIL_EXAM[:DIFFICULTY_1_TO_5[:WEIGHT]]`:

```bash
scholarkit plan Algorithms:10:5 OperatingSystems:7:4 LinearAlgebra:5:3 --hours 4 -o study_plan.md
```

---

## Python Library API

```python
from scholarkit import (
    Course,
    StudySubject,
    calculate_gpa,
    format_citation,
    generate_study_plan,
    resolve_identifier,
)

# 1. Fetch & format citation
work = resolve_identifier("1706.03762")
print(format_citation(work, style="apa"))

# 2. Compute CGPA
gpa_result = calculate_gpa(
    [Course("Algorithms", 4, "O"), Course("Compilers", 3, "A+")],
    scale=10.0,
)
print(gpa_result.term_gpa)

# 3. Generate spaced study plan
plan = generate_study_plan(
    [StudySubject("Algorithms", days_until_exam=10, difficulty=5)],
    daily_hours=3.5,
)
print(plan.totals_by_subject)
```

---

## Roadmap

- [ ] Chicago & Harvard citation style formatters
- [ ] PubMed (`PMID`) and ISBN book metadata resolvers
- [ ] Export study schedules to `.ics` (iCalendar) for Google/Apple Calendar import
- [ ] Custom institutional grading scale presets via `.toml` / `.json` config

---

## Contributing

Contributions, bug reports, and feature ideas are warmly welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) to get started and check open issues labeled `good first issue`.

## License

Distributed under the [MIT License](LICENSE).
