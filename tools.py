"""The tools the agent can call, and the code that runs them.

The model never touches the internet or your files directly. It can only ask
for one of these tools by name, and this file decides what each one does.
"""

import re

import edgar
import filings

# Filing pages must come from the SEC's own archive. Without this check the
# model could be tricked (for example by text inside a filing) into asking us
# to fetch some other address.
ALLOWED_URL_PREFIX = "https://www.sec.gov/Archives/edgar/data/"
FORMS = ("10-K", "10-Q")

DEFAULT_CHUNK_CHARS = 6000
MAX_CHUNK_CHARS = 12000
SNIPPET_RADIUS = 150

ANSWER_STATUSES = ("supported", "not_in_filings")
MIN_QUOTE_CHARS = 20
MAX_QUOTE_CHARS = 400

_sections_cache = {}

# Filings returned by list_filings in this run. Citations may only point at
# these, and this is where the company name and dates in the sources come from.
_known_filings = {}

# Quotes are compared after smoothing out curly quotes, dashes and spacing,
# so harmless typography differences do not cause a false failure.
_QUOTE_TRANSLATION = str.maketrans(
    {
        "‘": "'", "’": "'", "“": '"', "”": '"',
        "–": "-", "—": "-", " ": " ", "​": "",
    }
)


class ToolError(Exception):
    """The model asked for something we cannot do. The message goes back to it."""


def _check_filing(url, form):
    if not isinstance(url, str) or not url.startswith(ALLOWED_URL_PREFIX) or ".." in url or " " in url:
        raise ToolError("That is not a filing URL. Use a url returned by list_filings.")
    if form not in FORMS:
        raise ToolError(f"form must be one of {', '.join(FORMS)}.")


def _get_sections(url, form):
    """A filing's sections, downloaded and parsed once per run."""
    key = (url, form)
    if key not in _sections_cache:
        _sections_cache[key] = filings.load_filing(url, form)
    return _sections_cache[key]


def _find_section(sections, label):
    for key in sections:
        if key.lower() == str(label).strip().lower():
            return key
    raise ToolError(f"No section called '{label}'. Sections in this filing: {', '.join(sections)}.")


def find_company(ticker):
    company = edgar.find_company(ticker)
    return {"name": company["name"], "ticker": company["ticker"], "cik": company["cik"]}


def list_filings(ticker, form="10-K", limit=3):
    if form not in FORMS:
        raise ToolError(f"form must be one of {', '.join(FORMS)}.")
    limit = max(1, min(int(limit), 8))
    company = edgar.find_company(ticker)
    found = edgar.list_filings(company["cik"], forms=(form,), limit=limit)
    for f in found:
        _known_filings[f["url"]] = {
            "company": company["name"],
            "ticker": company["ticker"],
            "form": f["form"],
            "filing_date": f["filing_date"],
            "period_end": f["period_end"],
        }
    return {
        "company": company["name"],
        "ticker": company["ticker"],
        "filings": [
            {
                "form": f["form"],
                "filing_date": f["filing_date"],
                "period_end": f["period_end"],
                "url": f["url"],
            }
            for f in found
        ],
    }


def get_filing_outline(url, form):
    _check_filing(url, form)
    sections = _get_sections(url, form)
    return {
        "sections": [
            {"label": label, "heading": s["heading"], "words": s["words"]}
            for label, s in sections.items()
        ]
    }


def search_filing(url, form, query, max_results=8):
    _check_filing(url, form)
    query = str(query).strip()
    if not query:
        raise ToolError("query cannot be empty.")
    max_results = max(1, min(int(max_results), 15))

    needle = query.lower()
    matches = []
    for label, section in _get_sections(url, form).items():
        text = section["text"]
        lowered = text.lower()
        position = lowered.find(needle)
        while position != -1:
            start = max(0, position - SNIPPET_RADIUS)
            end = min(len(text), position + len(query) + SNIPPET_RADIUS)
            matches.append(
                {
                    "section": label,
                    "offset": position,
                    "snippet": text[start:end].replace("\n", " "),
                }
            )
            position = lowered.find(needle, position + len(query))

    result = {"total_matches": len(matches), "matches": matches[:max_results]}
    if not matches:
        result["note"] = "No exact matches. The search is for an exact word or phrase; try a shorter or different one."
    return result


def read_section(url, form, section, offset=0, max_chars=DEFAULT_CHUNK_CHARS):
    _check_filing(url, form)
    sections = _get_sections(url, form)
    label = _find_section(sections, section)
    text = sections[label]["text"]

    offset = max(0, int(offset))
    max_chars = max(500, min(int(max_chars), MAX_CHUNK_CHARS))
    end = min(len(text), offset + max_chars)

    # Prefer to stop at the end of a line so a paragraph is not cut in half.
    if end < len(text):
        newline = text.rfind("\n", offset + max_chars // 2, end)
        if newline != -1:
            end = newline + 1

    return {
        "section": label,
        "heading": sections[label]["heading"],
        "offset": offset,
        "text": text[offset:end],
        "next_offset": end if end < len(text) else None,
        "total_chars": len(text),
    }


def _normalize(text):
    return " ".join(str(text).translate(_QUOTE_TRANSLATION).lower().split())


def _check_citation(citation):
    """Returns (id, problem). problem is None when the quote is real."""
    try:
        citation_id = int(citation["id"])
        url = citation["url"]
        section = citation["section"]
        quote = str(citation["quote"]).strip()
    except (KeyError, TypeError, ValueError):
        return None, "Each citation needs an integer id, a url, a section and a quote."

    name = f"Citation [{citation_id}]"
    filing = _known_filings.get(url)
    if filing is None:
        return citation_id, f"{name}: the url is not a filing that list_filings returned in this conversation."
    if not MIN_QUOTE_CHARS <= len(quote) <= MAX_QUOTE_CHARS:
        return citation_id, (
            f"{name}: the quote must be {MIN_QUOTE_CHARS} to {MAX_QUOTE_CHARS} characters long "
            f"(it is {len(quote)})."
        )
    if "..." in quote or "…" in quote:
        return citation_id, f"{name}: a quote must be one continuous excerpt, with no ellipses."

    try:
        sections = _get_sections(url, filing["form"])
        label = _find_section(sections, section)
    except (ToolError, edgar.EdgarError) as error:
        return citation_id, f"{name}: {error}"

    if _normalize(quote) not in _normalize(sections[label]["text"]):
        return citation_id, (
            f"{name}: this quote was not found word for word in {label}. "
            "Copy it exactly from the text you read, or drop the claim."
        )
    return citation_id, None


def _render_answer(answer, citations):
    lines = [answer, "", "Sources"]
    for citation in sorted(citations, key=lambda c: int(c["id"])):
        filing = _known_filings[citation["url"]]
        lines.append(
            f"[{int(citation['id'])}] {filing['company']} {filing['form']} filed {filing['filing_date']}, "
            f"{citation['section']}: \"{str(citation['quote']).strip()}\""
        )
        lines.append(f"    {citation['url']}")
    return "\n".join(lines)


def submit_answer(answer, answer_status, citations=None):
    """The only way to finish. Every quote is checked against the real filing."""
    answer = str(answer).strip()
    citations = citations or []
    if not answer:
        raise ToolError("answer cannot be empty.")
    if answer_status not in ANSWER_STATUSES:
        raise ToolError(f"answer_status must be one of {', '.join(ANSWER_STATUSES)}.")

    markers = [int(m) for m in re.findall(r"\[(\d+)\]", answer)]

    if answer_status == "not_in_filings":
        if citations or markers:
            raise ToolError("A 'not_in_filings' answer must have no citations and no [n] markers.")
        return {"accepted": True, "rendered": answer}

    if not citations:
        raise ToolError(
            "A 'supported' answer needs at least one citation. If the filings do not say, "
            "use answer_status 'not_in_filings'."
        )

    problems = []
    ids = []
    for citation in citations:
        citation_id, problem = _check_citation(citation)
        if problem:
            problems.append(problem)
        if citation_id is not None:
            ids.append(citation_id)

    if len(ids) != len(set(ids)):
        problems.append("Citation ids must be unique.")
    for missing in sorted(set(markers) - set(ids)):
        problems.append(f"The answer uses [{missing}] but there is no citation with that id.")
    for unused in sorted(set(ids) - set(markers)):
        problems.append(f"Citation [{unused}] is never used in the answer. Add its marker or remove it.")

    if problems:
        return {"accepted": False, "problems": problems}
    return {"accepted": True, "rendered": _render_answer(answer, citations)}


TOOL_FUNCTIONS = {
    "find_company": find_company,
    "list_filings": list_filings,
    "get_filing_outline": get_filing_outline,
    "search_filing": search_filing,
    "read_section": read_section,
    "submit_answer": submit_answer,
}

TOOLS = [
    {
        "name": "find_company",
        "description": "Look up a US public company by its ticker symbol (for example AAPL). "
        "Returns the company's name and SEC identifier. Use this to check a ticker is valid.",
        "input_schema": {
            "type": "object",
            "properties": {"ticker": {"type": "string", "description": "Ticker symbol, such as AAPL."}},
            "required": ["ticker"],
        },
    },
    {
        "name": "list_filings",
        "description": "List a company's most recent annual reports (10-K) or quarterly reports (10-Q) "
        "from SEC EDGAR, newest first. Each filing has a url that the other tools need.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "form": {"type": "string", "enum": ["10-K", "10-Q"], "description": "Defaults to 10-K."},
                "limit": {"type": "integer", "description": "How many filings, 1 to 8. Defaults to 3."},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_filing_outline",
        "description": "List the numbered sections of one filing (such as 'Item 1A' for Risk Factors) "
        "with their headings and word counts. Use the url and form from list_filings.",
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}, "form": {"type": "string", "enum": ["10-K", "10-Q"]}},
            "required": ["url", "form"],
        },
    },
    {
        "name": "search_filing",
        "description": "Find where an exact word or phrase appears in one filing. Returns the section, "
        "the position within that section, and a short snippet for each match. Use this to locate "
        "the relevant part of a long filing, then read it with read_section.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "form": {"type": "string", "enum": ["10-K", "10-Q"]},
                "query": {"type": "string", "description": "An exact word or phrase, such as 'tariffs'."},
                "max_results": {"type": "integer", "description": "1 to 15. Defaults to 8."},
            },
            "required": ["url", "form", "query"],
        },
    },
    {
        "name": "read_section",
        "description": "Read part of one section of a filing. Long sections come back in pieces: "
        "if next_offset is not null, call again with offset set to next_offset to keep reading. "
        "Section labels look like 'Item 1A' for a 10-K, or 'Part I, Item 2' for a 10-Q.",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "form": {"type": "string", "enum": ["10-K", "10-Q"]},
                "section": {"type": "string", "description": "A label from get_filing_outline."},
                "offset": {"type": "integer", "description": "Where to start reading. Defaults to 0."},
            },
            "required": ["url", "form", "section"],
        },
    },
    {
        "name": "submit_answer",
        "description": "Give your final answer to the user. This is the only way to finish after reading "
        "filings. Put a marker like [1] right after each fact in the answer, and add a citation with the "
        "same id. Each citation names the filing url (from list_filings), the section label, and a short "
        "quote copied word for word from that section. The quotes are checked by code; if any is not "
        "found, the answer is rejected with the reasons so you can fix it. Use answer_status "
        "'not_in_filings' (no citations, no markers) when the filings do not contain the answer or the "
        "request is outside what you can do.",
        "input_schema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string", "description": "The answer in plain English, with [n] markers."},
                "answer_status": {"type": "string", "enum": ["supported", "not_in_filings"]},
                "citations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "url": {"type": "string", "description": "A url from list_filings."},
                            "section": {"type": "string", "description": "Such as 'Item 7'."},
                            "quote": {
                                "type": "string",
                                "description": "20 to 400 characters, one continuous excerpt copied exactly, no ellipses.",
                            },
                        },
                        "required": ["id", "url", "section", "quote"],
                    },
                },
            },
            "required": ["answer", "answer_status"],
        },
    },
]


def run_tool(name, tool_input):
    """Run a tool the model asked for. Problems become an error the model can read."""
    function = TOOL_FUNCTIONS.get(name)
    if function is None:
        return {"error": f"Unknown tool: {name}"}
    try:
        return function(**tool_input)
    except (ToolError, edgar.EdgarError) as error:
        return {"error": str(error)}
    except (TypeError, ValueError) as error:
        return {"error": f"Bad arguments for {name}: {error}"}
