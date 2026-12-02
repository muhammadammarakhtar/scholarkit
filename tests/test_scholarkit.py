"""Unit test suite for scholarkit."""

from __future__ import annotations

import datetime as dt
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scholarkit.citations import (
    Author,
    WorkMetadata,
    append_to_bib_file,
    classify_identifier,
    format_citation,
    parse_arxiv_atom,
    parse_crossref_message,
)
from scholarkit.cli import main
from scholarkit.gpa import (
    Course,
    calculate_gpa,
    load_courses_csv,
    parse_course_spec,
    required_average_for_target,
)
from scholarkit.planner import (
    format_plan_markdown,
    generate_study_plan,
    parse_subject_spec,
)

SAMPLE_ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All You Need</title>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:primary_category term="cs.CL"/>
  </entry>
</feed>
"""


class TestCitations(unittest.TestCase):
    def test_classify_identifier(self) -> None:
        self.assertEqual(classify_identifier("https://doi.org/10.1038/nature14539"), ("doi", "10.1038/nature14539"))
        self.assertEqual(classify_identifier("doi:10.1145/3292500.3330701"), ("doi", "10.1145/3292500.3330701"))
        self.assertEqual(classify_identifier("https://arxiv.org/abs/1706.03762v7"), ("arxiv", "1706.03762v7"))
        self.assertEqual(classify_identifier("2303.08774"), ("arxiv", "2303.08774"))
        with self.assertRaises(ValueError):
            classify_identifier("not-an-identifier")

    def test_parse_crossref_and_formats(self) -> None:
        msg = {
            "title": ["Deep Learning"],
            "author": [
                {"given": "Yann", "family": "LeCun"},
                {"given": "Yoshua", "family": "Bengio"},
                {"given": "Geoffrey", "family": "Hinton"},
            ],
            "published-print": {"date-parts": [[2015, 5, 28]]},
            "container-title": ["Nature"],
            "volume": "521",
            "issue": "7553",
            "page": "436-444",
            "DOI": "10.1038/nature14539",
            "type": "journal-article",
        }
        work = parse_crossref_message(msg)
        self.assertEqual(work.citation_key, "lecun2015deep")

        bib = format_citation(work, "bibtex")
        self.assertIn("@article{lecun2015deep,", bib)
        self.assertIn("pages = {436--444}", bib)

        apa = format_citation(work, "apa")
        self.assertIn("LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep Learning.", apa)

        ieee = format_citation(work, "ieee")
        self.assertIn('Y. LeCun, Y. Bengio, and G. Hinton, "Deep Learning,"', ieee)

        mla = format_citation(work, "mla")
        self.assertIn('LeCun, Yann, et al. "Deep Learning."', mla)

    def test_parse_arxiv_atom_and_bib_dedup(self) -> None:
        work = parse_arxiv_atom(SAMPLE_ARXIV_ATOM, requested_id="1706.03762")
        self.assertEqual(work.year, 2017)
        self.assertEqual(work.primary_class, "cs.CL")
        bib = format_citation(work, "bibtex")
        self.assertIn("archivePrefix = {arXiv}", bib)
        self.assertIn("eprint = {1706.03762}", bib)

        with tempfile.TemporaryDirectory() as tmp:
            bib_file = Path(tmp) / "refs.bib"
            self.assertTrue(append_to_bib_file(bib_file, bib))
            self.assertFalse(append_to_bib_file(bib_file, bib))


class TestGPA(unittest.TestCase):
    def test_4_0_scale_and_cumulative(self) -> None:
        courses = [parse_course_spec("CS101:4:A"), parse_course_spec("MATH201:3:B+")]
        res = calculate_gpa(courses, scale=4.0, prior_gpa=3.5, prior_credits=20)
        self.assertAlmostEqual(res.term_gpa, (16.0 + 9.9) / 7.0, places=4)
        self.assertEqual(res.cumulative_credits, 27.0)

    def test_10_0_scale_and_csv_and_forecast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "grades.csv"
            csv_path.write_text("name,credits,grade\nDSA,4,O\nDBMS,3,A+\nOS,3,8.5\n", encoding="utf-8")
            courses = load_courses_csv(csv_path)
            res = calculate_gpa(courses, scale=10.0)
            expected = (4 * 10.0 + 3 * 9.0 + 3 * 8.5) / 10.0
            self.assertAlmostEqual(res.term_gpa, expected, places=4)

            forecast = required_average_for_target(
                current_gpa=8.0,
                current_credits=40.0,
                remaining_credits=20.0,
                target_gpa=8.5,
                scale=10.0,
            )
            self.assertAlmostEqual(forecast.required_average, 9.5, places=4)
            self.assertTrue(forecast.achievable)


class TestPlannerAndCLI(unittest.TestCase):
    def test_study_plan_generation(self) -> None:
        subjects = [parse_subject_spec("Algorithms:5:5"), parse_subject_spec("Networks:3:3")]
        plan = generate_study_plan(subjects, daily_hours=4.0, start_date=dt.date(2026, 12, 3))
        self.assertEqual(plan.horizon_days, 5)
        self.assertAlmostEqual(sum(plan.totals_by_subject.values()), 20.0, places=2)
        md = format_plan_markdown(plan)
        self.assertIn("| Algorithms |", md)

    def test_cli_commands(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["gpa", "--scale", "10", "DSA:4:O", "OS:4:A+"])
        self.assertEqual(rc, 0)
        self.assertIn("9.50 / 10", buf.getvalue())

        sample_work = WorkMetadata(
            title="Attention Is All You Need",
            authors=[Author("Ashish", "Vaswani")],
            year=2017,
            arxiv_id="1706.03762",
        )
        cite_buf = io.StringIO()
        with patch("scholarkit.cli.resolve_identifier", return_value=sample_work), redirect_stdout(cite_buf):
            rc_cite = main(["cite", "1706.03762", "--format", "json"])
        self.assertEqual(rc_cite, 0)
        parsed = json.loads(cite_buf.getvalue())
        self.assertEqual(parsed["citation_key"], "vaswani2017attention")


if __name__ == "__main__":
    unittest.main()
