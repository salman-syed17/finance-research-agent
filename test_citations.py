"""Offline checks for submit_answer's citation verification. No network needed.

Run:  python test_citations.py
"""

import tools

URL = "https://www.sec.gov/Archives/edgar/data/1/000000000000000001/doc.htm"
SECTION_TEXT = (
    "Competition is intense. The Company’s products face “strong” rivals "
    "— including new entrants.\nWe may not be able to hire enough people."
)
QUOTE = "The Company's products face \"strong\" rivals - including new entrants."


def setup():
    tools._known_filings.clear()
    tools._known_filings[URL] = {
        "company": "Example Corp", "ticker": "EX", "form": "10-K",
        "filing_date": "2026-01-02", "period_end": "2025-12-31",
    }
    tools._sections_cache.clear()
    tools._sections_cache[(URL, "10-K")] = {
        "Item 1A": {"heading": "Item 1A. Risk Factors", "text": SECTION_TEXT, "words": 20}
    }


def cite(i=1, quote=QUOTE, url=URL, section="Item 1A"):
    return {"id": i, "url": url, "section": section, "quote": quote}


def submit(answer, status="supported", citations=None):
    return tools.run_tool(
        "submit_answer", {"answer": answer, "answer_status": status, "citations": citations or []}
    )


def test_accepts_exact_quote_despite_typography():
    setup()
    result = submit("Rivals are strong [1].", citations=[cite()])
    assert result["accepted"], result
    assert "Example Corp 10-K filed 2026-01-02, Item 1A" in result["rendered"]
    assert URL in result["rendered"]


def test_rejects_quote_not_in_section():
    setup()
    result = submit("Claim [1].", citations=[cite(quote="The company expects profits to double next year.")])
    assert not result["accepted"]
    assert "not found word for word" in result["problems"][0]


def test_rejects_ellipsis_and_short_quotes():
    setup()
    assert not submit("A [1].", citations=[cite(quote="Competition is intense ... new entrants.")])["accepted"]
    assert not submit("A [1].", citations=[cite(quote="Competition")])["accepted"]


def test_rejects_unknown_url():
    setup()
    result = submit("A [1].", citations=[cite(url="https://www.sec.gov/Archives/edgar/data/9/x/y.htm")])
    assert not result["accepted"]
    assert "list_filings" in result["problems"][0]


def test_marker_and_citation_ids_must_match():
    setup()
    assert not submit("A [2].", citations=[cite(1)])["accepted"]
    assert not submit("A with no marker.", citations=[cite(1)])["accepted"]


def test_status_rules():
    setup()
    assert "error" in submit("A [1].", status="supported", citations=[])
    assert "error" in submit("No.", status="not_in_filings", citations=[cite()])
    assert "error" in submit("No [1].", status="not_in_filings")
    assert submit("The filings do not say.", status="not_in_filings")["accepted"]
    assert "error" in submit("x", status="maybe")


def test_one_quote_cannot_back_two_claims():
    setup()
    result = submit("Rivals are strong [1]. New entrants are arriving [1].", citations=[cite()])
    assert not result["accepted"]
    assert "used 2 times" in result["problems"][0]
    # a group of different quotes for one claim is fine
    tools._sections_cache[(URL, "10-K")]["Item 1A"]["text"] += "\nWe may not be able to hire enough people."
    ok = submit("Rivals are strong and hiring is hard [1][2].",
                citations=[cite(1), cite(2, quote="We may not be able to hire enough people.")])
    assert ok["accepted"], ok


def test_a_claim_cannot_be_very_long():
    setup()
    long_claim = "Rivals are strong. " + "More detail here. " * 30
    result = submit(long_claim + "[1]", citations=[cite()])
    assert not result["accepted"]
    assert "characters long" in result["problems"][0]
    # the same text split into short sentences, each with its own quote, would be allowed
    assert submit("Rivals are strong [1].", citations=[cite()])["accepted"]


def test_markers_after_the_full_stop_are_read_correctly():
    segments = tools.claim_segments("It lists risks. [1] Another point. [2]\n- A bullet. [3][4]")
    assert segments == [([1], "It lists risks"), ([2], "Another point"), ([3, 4], "A bullet")]


def test_markers_must_come_after_their_sentence():
    setup()
    # prefix style: marker after a colon, or opening a line
    for bad in ["Competition: [1] Rivals are strong.", "[1] Rivals are strong.", "- [1] Rivals are strong.",
                "Heading\n1. [1] Rivals are strong."]:
        result = submit(bad, citations=[cite()])
        assert not result["accepted"], bad
        assert "END of the sentence" in result["problems"][0]
    # postfix style is fine, including a heading on the same line as the sentence
    assert submit("Competition: Rivals are strong [1].", citations=[cite()])["accepted"]
    assert submit("Rivals are strong. [1]", citations=[cite()])["accepted"]
    assert submit("- Rivals are strong [1].", citations=[cite()])["accepted"]


if __name__ == "__main__":
    test_accepts_exact_quote_despite_typography()
    test_rejects_quote_not_in_section()
    test_rejects_ellipsis_and_short_quotes()
    test_rejects_unknown_url()
    test_marker_and_citation_ids_must_match()
    test_status_rules()
    test_one_quote_cannot_back_two_claims()
    test_a_claim_cannot_be_very_long()
    test_markers_after_the_full_stop_are_read_correctly()
    test_markers_must_come_after_their_sentence()
    print("All 10 checks passed.")
