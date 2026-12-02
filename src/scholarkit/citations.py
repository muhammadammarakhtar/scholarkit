"""Resolve DOI and arXiv identifiers and format academic citations."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

CitationStyle = Literal["bibtex", "apa", "ieee", "mla", "json"]

USER_AGENT = "scholarkit/0.1.0 (https://github.com/muhammadammarakhtar/scholarkit)"

_DOI_RE = re.compile(r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?(10\.\d{4,9}/[^\s]+)", re.IGNORECASE)
_ARXIV_NEW_RE = re.compile(
    r"(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?$",
    re.IGNORECASE,
)
_ARXIV_OLD_RE = re.compile(
    r"(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?([a-z\-]+(?:\.[a-z]{2})?/\d{7}(?:v\d+)?)(?:\.pdf)?$",
    re.IGNORECASE,
)
_STOPWORDS = {"a", "an", "the", "on", "in", "of", "for", "and", "to", "with", "from", "by"}


@dataclass(frozen=True)
class Author:
    """Represents a publication author."""

    given: str
    family: str

    @property
    def full_name(self) -> str:
        if self.given and self.family:
            return f"{self.given} {self.family}"
        return self.family or self.given

    @property
    def initials(self) -> str:
        parts = [p for p in re.split(r"[\s\-]+", self.given.strip()) if p]
        return " ".join(f"{p[0].upper()}." for p in parts)


@dataclass(frozen=True)
class WorkMetadata:
    """Normalized bibliographic metadata for a scholarly work."""

    title: str
    authors: list[Author] = field(default_factory=list)
    year: int | None = None
    container_title: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    primary_class: str | None = None
    url: str | None = None
    work_type: str = "article"

    @property
    def canonical_url(self) -> str | None:
        if self.doi:
            return f"https://doi.org/{self.doi}"
        if self.arxiv_id:
            return f"https://arxiv.org/abs/{self.arxiv_id}"
        return self.url

    @property
    def citation_key(self) -> str:
        first_family = "unknown"
        if self.authors and self.authors[0].family:
            first_family = re.sub(r"[^a-z0-9]", "", self.authors[0].family.lower()) or "unknown"
        year_part = str(self.year) if self.year else "nd"
        words = re.findall(r"[a-z0-9]+", self.title.lower())
        title_word = next((w for w in words if w not in _STOPWORDS), words[0] if words else "work")
        return f"{first_family}{year_part}{title_word}"


def classify_identifier(raw: str) -> tuple[Literal["doi", "arxiv"], str]:
    """Detect whether *raw* is a DOI or an arXiv identifier and return ``(kind, normalized_id)``."""
    cleaned = raw.strip()
    doi_match = _DOI_RE.match(cleaned)
    if doi_match:
        return "doi", doi_match.group(1).rstrip(".,;)")
    arxiv_new = _ARXIV_NEW_RE.match(cleaned)
    if arxiv_new:
        return "arxiv", arxiv_new.group(1)
    arxiv_old = _ARXIV_OLD_RE.match(cleaned)
    if arxiv_old:
        return "arxiv", arxiv_old.group(1)
    raise ValueError(
        f"Unrecognized identifier '{raw}'. Provide a valid DOI (e.g. 10.1038/nature14539) "
        "or arXiv ID (e.g. 1706.03762)."
    )


def _split_full_name(name: str) -> Author:
    cleaned = " ".join(name.strip().split())
    if not cleaned:
        return Author(given="", family="Unknown")
    if "," in cleaned:
        family, given = [part.strip() for part in cleaned.split(",", 1)]
        return Author(given=given, family=family)
    parts = cleaned.split(" ")
    if len(parts) == 1:
        return Author(given="", family=parts[0])
    return Author(given=" ".join(parts[:-1]), family=parts[-1])


def parse_crossref_message(msg: dict) -> WorkMetadata:
    """Convert a Crossref ``message`` payload into :class:`WorkMetadata`."""
    titles = msg.get("title") or []
    raw_title = titles[0] if titles else "Untitled"
    title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw_title)).strip()

    authors: list[Author] = []
    for item in msg.get("author") or []:
        given = (item.get("given") or "").strip()
        family = (item.get("family") or item.get("name") or "").strip()
        if given or family:
            authors.append(Author(given=given, family=family))

    year: int | None = None
    for date_field in ("published-print", "published-online", "issued", "created"):
        date_parts = (msg.get(date_field) or {}).get("date-parts")
        if date_parts and date_parts[0] and isinstance(date_parts[0][0], int):
            year = date_parts[0][0]
            break

    containers = msg.get("container-title") or []
    container_title = containers[0].strip() if containers else None

    cr_type = (msg.get("type") or "journal-article").lower()
    if "proceedings" in cr_type:
        work_type = "inproceedings"
    elif "book" in cr_type:
        work_type = "book"
    else:
        work_type = "article"

    doi = (msg.get("DOI") or "").strip() or None
    return WorkMetadata(
        title=title,
        authors=authors,
        year=year,
        container_title=container_title,
        volume=msg.get("volume"),
        issue=msg.get("issue"),
        pages=msg.get("page"),
        publisher=msg.get("publisher"),
        doi=doi,
        url=msg.get("URL") or (f"https://doi.org/{doi}" if doi else None),
        work_type=work_type,
    )


def parse_arxiv_atom(xml_text: str, requested_id: str | None = None) -> WorkMetadata:
    """Convert an arXiv Atom XML response into :class:`WorkMetadata`."""
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }
    root = ET.fromstring(xml_text)
    entry = root.find("atom:entry", ns)
    if entry is None:
        raise LookupError(f"No arXiv entry found for '{requested_id or ''}'.")

    raw_title = entry.findtext("atom:title", default="", namespaces=ns).strip()
    if not raw_title or raw_title.lower() == "error":
        summary = entry.findtext("atom:summary", default="arXiv entry not found.", namespaces=ns)
        raise LookupError(summary.strip())
    title = re.sub(r"\s+", " ", raw_title)

    authors = [
        _split_full_name(el.findtext("atom:name", default="", namespaces=ns))
        for el in entry.findall("atom:author", ns)
    ]

    published = entry.findtext("atom:published", default="", namespaces=ns).strip()
    year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None

    entry_id_url = entry.findtext("atom:id", default="", namespaces=ns).strip()
    arxiv_id = requested_id
    if entry_id_url and "/abs/" in entry_id_url:
        arxiv_id = entry_id_url.split("/abs/", 1)[1]

    doi = entry.findtext("arxiv:doi", default="", namespaces=ns).strip() or None
    journal_ref = entry.findtext("arxiv:journal_ref", default="", namespaces=ns).strip() or None
    primary_cat = entry.find("arxiv:primary_category", ns)
    primary_class = primary_cat.attrib.get("term") if primary_cat is not None else None

    return WorkMetadata(
        title=title,
        authors=authors,
        year=year,
        container_title=journal_ref or (f"arXiv preprint arXiv:{arxiv_id}" if arxiv_id else "arXiv"),
        doi=doi,
        arxiv_id=arxiv_id,
        primary_class=primary_class,
        url=f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else entry_id_url or None,
        work_type="misc" if not journal_ref else "article",
    )


def fetch_doi_metadata(doi: str, timeout: float = 15.0) -> WorkMetadata:
    """Fetch metadata for *doi* from the public Crossref REST API."""
    encoded = urllib.parse.quote(doi, safe="")
    url = f"https://api.crossref.org/works/{encoded}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LookupError(f"DOI not found: {doi}") from exc
        raise ConnectionError(f"Crossref HTTP {exc.code} while resolving DOI '{doi}'.") from exc
    except urllib.error.URLError as exc:
        raise ConnectionError(f"Network error resolving DOI '{doi}': {exc.reason}") from exc
    return parse_crossref_message(payload.get("message") or {})


def fetch_arxiv_metadata(arxiv_id: str, timeout: float = 15.0) -> WorkMetadata:
    """Fetch metadata for *arxiv_id* from the official arXiv Atom API."""
    encoded = urllib.parse.quote(arxiv_id, safe="")
    url = f"https://export.arxiv.org/api/query?id_list={encoded}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_text = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise ConnectionError(f"arXiv API HTTP {exc.code} while resolving '{arxiv_id}'.") from exc
    except urllib.error.URLError as exc:
        raise ConnectionError(f"Network error resolving arXiv '{arxiv_id}': {exc.reason}") from exc
    return parse_arxiv_atom(xml_text, requested_id=arxiv_id)


def resolve_identifier(identifier: str, timeout: float = 15.0) -> WorkMetadata:
    """Auto-detect DOI or arXiv ID and fetch its :class:`WorkMetadata`."""
    kind, normalized = classify_identifier(identifier)
    if kind == "doi":
        return fetch_doi_metadata(normalized, timeout=timeout)
    return fetch_arxiv_metadata(normalized, timeout=timeout)


def _escape_bibtex(value: str) -> str:
    return value.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")


def _format_bibtex(work: WorkMetadata) -> str:
    entry_type = work.work_type if work.work_type in {"article", "inproceedings", "book", "misc"} else "article"
    fields: list[tuple[str, str]] = [("title", f"{{{work.title}}}")]
    if work.authors:
        author_str = " and ".join(
            f"{a.family}, {a.given}" if a.given else a.family for a in work.authors
        )
        fields.append(("author", author_str))
    if work.year is not None:
        fields.append(("year", str(work.year)))
    if work.container_title:
        field_name = "booktitle" if entry_type == "inproceedings" else "journal"
        if entry_type != "misc" or not work.arxiv_id:
            fields.append((field_name, _escape_bibtex(work.container_title)))
    if work.volume:
        fields.append(("volume", str(work.volume)))
    if work.issue:
        fields.append(("number", str(work.issue)))
    if work.pages:
        fields.append(("pages", work.pages.replace("-", "--") if "--" not in work.pages else work.pages))
    if work.publisher and entry_type in {"book", "inproceedings"}:
        fields.append(("publisher", _escape_bibtex(work.publisher)))
    if work.arxiv_id:
        clean_arxiv = re.sub(r"v\d+$", "", work.arxiv_id)
        fields.append(("eprint", clean_arxiv))
        fields.append(("archivePrefix", "arXiv"))
        if work.primary_class:
            fields.append(("primaryClass", work.primary_class))
    if work.doi:
        fields.append(("doi", work.doi))
    if work.canonical_url:
        fields.append(("url", work.canonical_url))

    lines = [f"@{entry_type}{{{work.citation_key},"]
    for idx, (k, v) in enumerate(fields):
        comma = "," if idx < len(fields) - 1 else ""
        lines.append(f"  {k} = {{{v}}}{comma}")
    lines.append("}")
    return "\n".join(lines)


def _format_apa(work: WorkMetadata) -> str:
    def fmt_author(a: Author) -> str:
        return f"{a.family}, {a.initials}".strip(", ") if a.initials else a.family

    if not work.authors:
        author_part = "Unknown."
    elif len(work.authors) == 1:
        author_part = fmt_author(work.authors[0])
    elif len(work.authors) <= 20:
        formatted = [fmt_author(a) for a in work.authors]
        author_part = ", ".join(formatted[:-1]) + f", & {formatted[-1]}"
    else:
        formatted = [fmt_author(a) for a in work.authors[:19]] + [fmt_author(work.authors[-1])]
        author_part = ", ".join(formatted[:-1]) + f", ... {formatted[-1]}"

    if not author_part.endswith("."):
        author_part += "."

    year_part = f"({work.year})." if work.year else "(n.d.)."
    parts = [author_part, year_part, f"{work.title}."]

    if work.container_title:
        venue = work.container_title
        if work.volume:
            venue += f", {work.volume}"
            if work.issue:
                venue += f"({work.issue})"
        if work.pages:
            venue += f", {work.pages}"
        parts.append(f"{venue}.")

    if work.canonical_url:
        parts.append(work.canonical_url)

    return " ".join(parts)


def _format_ieee(work: WorkMetadata) -> str:
    def fmt_author(a: Author) -> str:
        return f"{a.initials} {a.family}".strip()

    if not work.authors:
        author_part = "Unknown"
    elif len(work.authors) == 1:
        author_part = fmt_author(work.authors[0])
    elif len(work.authors) == 2:
        author_part = f"{fmt_author(work.authors[0])} and {fmt_author(work.authors[1])}"
    elif len(work.authors) <= 6:
        formatted = [fmt_author(a) for a in work.authors]
        author_part = ", ".join(formatted[:-1]) + f", and {formatted[-1]}"
    else:
        author_part = f"{fmt_author(work.authors[0])} et al."

    segments = [f'{author_part}, "{work.title},"']
    if work.container_title:
        segments.append(work.container_title + ",")
    if work.volume:
        segments.append(f"vol. {work.volume},")
    if work.issue:
        segments.append(f"no. {work.issue},")
    if work.pages:
        segments.append(f"pp. {work.pages},")
    if work.year:
        segments.append(f"{work.year},")
    if work.doi:
        segments.append(f"doi: {work.doi}.")
    elif work.canonical_url:
        segments.append(f"[Online]. Available: {work.canonical_url}")

    text = " ".join(segments)
    if text.endswith(","):
        text = text[:-1] + "."
    return text


def _format_mla(work: WorkMetadata) -> str:
    if not work.authors:
        author_part = "Unknown."
    elif len(work.authors) == 1:
        a = work.authors[0]
        author_part = f"{a.family}, {a.given}." if a.given else f"{a.family}."
    elif len(work.authors) == 2:
        a1, a2 = work.authors[0], work.authors[1]
        first = f"{a1.family}, {a1.given}" if a1.given else a1.family
        author_part = f"{first}, and {a2.full_name}."
    else:
        a1 = work.authors[0]
        first = f"{a1.family}, {a1.given}" if a1.given else a1.family
        author_part = f"{first}, et al."

    author_part = re.sub(r"\.\.$", ".", author_part)
    tail: list[str] = []
    if work.container_title:
        tail.append(work.container_title)
    if work.volume:
        tail.append(f"vol. {work.volume}")
    if work.issue:
        tail.append(f"no. {work.issue}")
    if work.year:
        tail.append(str(work.year))
    if work.pages:
        tail.append(f"pp. {work.pages}")

    venue_block = (", ".join(tail) + ".") if tail else ""
    parts = [author_part, f'"{work.title}."']
    if venue_block:
        parts.append(venue_block)
    if work.canonical_url:
        parts.append(f"{work.canonical_url}.")
    return " ".join(parts)


def format_citation(work: WorkMetadata, style: CitationStyle = "bibtex") -> str:
    """Format *work* in ``bibtex``, ``apa``, ``ieee``, ``mla``, or ``json`` style."""
    normalized = style.lower()
    if normalized == "bibtex":
        return _format_bibtex(work)
    if normalized == "apa":
        return _format_apa(work)
    if normalized == "ieee":
        return _format_ieee(work)
    if normalized == "mla":
        return _format_mla(work)
    if normalized == "json":
        data = asdict(work)
        data["citation_key"] = work.citation_key
        data["canonical_url"] = work.canonical_url
        return json.dumps(data, indent=2, ensure_ascii=False)
    raise ValueError(f"Unsupported citation style '{style}'. Choose bibtex, apa, ieee, mla, or json.")


def append_to_bib_file(bib_path: Path | str, bibtex_entry: str) -> bool:
    """Append *bibtex_entry* to *bib_path* unless an entry with the same key already exists.

    Returns ``True`` if appended, or ``False`` if skipped as a duplicate.
    """
    path = Path(bib_path)
    key_match = re.match(r"@\w+\{([^,\s]+),", bibtex_entry.strip())
    entry_key = key_match.group(1) if key_match else None

    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if entry_key and re.search(rf"@\w+\{{\s*{re.escape(entry_key)}\s*,", existing):
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    separator = "" if not existing or existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    path.write_text(existing + separator + bibtex_entry.strip() + "\n", encoding="utf-8")
    return True
