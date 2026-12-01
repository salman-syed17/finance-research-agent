"""Download a filing from SEC EDGAR and split it into its numbered sections.

A 10-K (annual report) is organised into "Items": Item 1 is the business,
Item 1A is Risk Factors, Item 7 is management's discussion, and so on. A 10-Q
(quarterly report) has the same idea but is split into Part I and Part II.

Try it:
    python filings.py AAPL              outline of Apple's latest 10-K
    python filings.py AAPL "Item 1A"    start of its Risk Factors section
    python filings.py AAPL "Part I, Item 2" 10-Q
                                        a section of its latest 10-Q
"""

import re
import sys
import warnings
from collections import OrderedDict
from pathlib import Path

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

import edgar

# Modern filings are XML-flavoured web pages. Reading them with the HTML parser
# works fine for plain text, so the "this looks like XML" warning is just noise.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

CACHE_DIR = Path(__file__).parent / "cache"

# Tags that start a new line of text when a filing is turned into plain text.
BLOCK_TAGS = [
    "p", "div", "tr", "li", "table", "section",
    "h1", "h2", "h3", "h4", "h5", "h6",
]

# "Item 1A." or "PART II, ITEM 1A -" at the start of a line.
ITEM_LINE = re.compile(
    r"^(?:part\s+(iv|iii|ii|i)\b[\s.,:–—-]*)?item\s+(\d{1,2}[a-c]?)\b",
    re.IGNORECASE,
)
PART_LINE = re.compile(r"^part\s+(iv|iii|ii|i)\b", re.IGNORECASE)

# Real headings are short. Longer lines that start with "Item 7" are sentences.
MAX_HEADING_LENGTH = 160


# Page footers such as "Apple Inc. | 2026 Form 10-K | 5" are noise in the text.
PAGE_FOOTER = re.compile(r"\|\s*\d{4}\s+Form\s+10-[KQ]\s*\|\s*\d+\s*$", re.IGNORECASE)


def html_to_text(html):
    """Turn a filing's HTML into plain text, one paragraph or table row per line."""
    soup = BeautifulSoup(html, "lxml")

    # Remove scripts, styles and the hidden block of machine-readable tags.
    for tag in soup(["script", "style", "ix:header"]):
        if not tag.decomposed:
            tag.decompose()

    for br in soup.find_all("br"):
        br.replace_with("\n")
    for cell in soup.find_all(["td", "th"]):
        cell.append(" ")
    for block in soup.find_all(BLOCK_TAGS):
        block.append("\n")

    raw = soup.get_text().replace("\xa0", " ").replace("​", "")

    lines = []
    for line in raw.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line and not PAGE_FOOTER.search(line):
            lines.append(line)
    return "\n".join(lines)


def split_sections(text, form="10-K"):
    """Split filing text into sections keyed by label ("Item 1A").

    A filing's table of contents also lists every item, so each item can be
    found twice. The real section is the longer one, so we keep that. Running
    page headers that repeat an item's name are merged into that item.
    """
    lines = text.split("\n")
    is_quarterly = form.upper().startswith("10-Q")

    current_part = None
    headings = []  # (key, label, line number)
    for number, line in enumerate(lines):
        if len(line) > MAX_HEADING_LENGTH:
            continue

        match = ITEM_LINE.match(line)
        if match:
            if match.group(1):
                current_part = match.group(1).upper()
            item = match.group(2).upper()
            if is_quarterly and current_part:
                label = f"Part {current_part}, Item {item}"
            else:
                label = f"Item {item}"
            headings.append((label, line, number))
            continue

        part_match = PART_LINE.match(line)
        if part_match and len(line) < 80:
            current_part = part_match.group(1).upper()

    # Some filings repeat "Item 1" as a running header at the top of every page.
    # Headings with the same label side by side belong to one section, so merge
    # them into one run instead of treating each page header as a new start.
    runs = []  # (label, first heading, start line)
    for label, heading, start in headings:
        if runs and runs[-1][0] == label:
            continue
        runs.append((label, heading, start))

    best = {}
    for index, (label, heading, start) in enumerate(runs):
        end = runs[index + 1][2] if index + 1 < len(runs) else len(lines)
        body = "\n".join(lines[start:end])
        if label not in best or len(body) > len(best[label]["text"]):
            best[label] = {"heading": heading, "start": start, "text": body}

    sections = OrderedDict()
    for label, info in sorted(best.items(), key=lambda pair: pair[1]["start"]):
        sections[label] = {
            "heading": info["heading"],
            "text": info["text"],
            "words": len(info["text"].split()),
        }
    return sections


def download_filing(url):
    """The filing's HTML, downloaded once and then kept in the cache folder."""
    CACHE_DIR.mkdir(exist_ok=True)
    name = url.split("/data/")[-1].replace("/", "_")
    path = CACHE_DIR / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    html = edgar.get_document(url)
    path.write_text(html, encoding="utf-8")
    return html


def load_filing(url, form="10-K"):
    """Download a filing and return its sections."""
    return split_sections(html_to_text(download_filing(url)), form)


def main():
    if len(sys.argv) < 2:
        print('Usage: python filings.py TICKER ["Item 1A"] [10-K or 10-Q]')
        return

    ticker = sys.argv[1]
    wanted = sys.argv[2] if len(sys.argv) > 2 else None
    form = sys.argv[3].upper() if len(sys.argv) > 3 else "10-K"

    try:
        company = edgar.find_company(ticker)
        filings = edgar.list_filings(company["cik"], forms=(form,), limit=1)
        if not filings:
            print(f"No {form} found for {company['name']}.")
            return
        filing = filings[0]
        sections = load_filing(filing["url"], form)
    except edgar.EdgarError as error:
        print(f"FAILED: {error}")
        return

    print(f"{company['name']} {form}, filed {filing['filing_date']}, period ending {filing['period_end']}")
    if not sections:
        print("I could not find any numbered sections in this filing.")
        return

    if wanted is None:
        for label, section in sections.items():
            print(f"  {label:<18} {section['words']:>7} words   {section['heading'][:60]}")
        return

    match = next((key for key in sections if key.lower() == wanted.lower()), None)
    if match is None:
        print(f"No section called '{wanted}'. Sections found: {', '.join(sections)}")
        return
    print()
    print(sections[match]["text"][:2000])
    print(f"\n... ({sections[match]['words']} words in total)")


if __name__ == "__main__":
    main()
