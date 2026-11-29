"""Offline checks for the tools. No internet or API key needed.

Run:  python test_tools.py
"""

import tools

URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm"

LONG_TEXT = "\n".join(f"Line {i}: tariffs and supply chains matter here." for i in range(400))

SECTIONS = {
    "Item 1A": {"heading": "Item 1A. Risk Factors", "text": LONG_TEXT, "words": len(LONG_TEXT.split())},
    "Item 7": {"heading": "Item 7. MD&A", "text": "Revenue rose. Tariffs were a factor.", "words": 6},
}


def with_fake_filing(test):
    """Run a test with the filing download replaced by SECTIONS."""
    original = tools._get_sections
    tools._get_sections = lambda url, form: SECTIONS
    try:
        test()
    finally:
        tools._get_sections = original


def test_rejects_urls_outside_the_sec_archive():
    for bad in ["https://evil.example.com/x.htm", "http://www.sec.gov/Archives/edgar/data/1/a.htm",
                URL + "/../../secret", "", None]:
        result = tools.run_tool("get_filing_outline", {"url": bad, "form": "10-K"})
        assert "error" in result, bad


def test_rejects_unknown_form_tool_and_missing_arguments():
    assert "error" in tools.run_tool("get_filing_outline", {"url": URL, "form": "8-K"})
    assert "error" in tools.run_tool("no_such_tool", {})
    assert "error" in tools.run_tool("read_section", {"url": URL})


def test_outline_lists_sections():
    def check():
        result = tools.run_tool("get_filing_outline", {"url": URL, "form": "10-K"})
        assert [s["label"] for s in result["sections"]] == ["Item 1A", "Item 7"]
    with_fake_filing(check)


def test_reading_in_pieces_gives_back_the_whole_section():
    def check():
        pieces, offset = [], 0
        while offset is not None:
            result = tools.run_tool(
                "read_section", {"url": URL, "form": "10-K", "section": "item 1a", "offset": offset}
            )
            pieces.append(result["text"])
            offset = result["next_offset"]
        assert len(pieces) > 1
        assert "".join(pieces) == LONG_TEXT
    with_fake_filing(check)


def test_unknown_section_lists_the_real_ones():
    def check():
        result = tools.run_tool("read_section", {"url": URL, "form": "10-K", "section": "Item 99"})
        assert "Item 1A" in result["error"]
    with_fake_filing(check)


def test_search_reports_section_and_exact_position():
    def check():
        result = tools.run_tool(
            "search_filing", {"url": URL, "form": "10-K", "query": "Tariffs", "max_results": 3}
        )
        assert result["total_matches"] == 401
        assert len(result["matches"]) == 3
        first = result["matches"][0]
        text = SECTIONS[first["section"]]["text"]
        assert text[first["offset"]: first["offset"] + 7].lower() == "tariffs"
    with_fake_filing(check)


def test_search_with_no_matches_says_so():
    def check():
        result = tools.run_tool("search_filing", {"url": URL, "form": "10-K", "query": "zebra"})
        assert result["total_matches"] == 0 and "note" in result
    with_fake_filing(check)


if __name__ == "__main__":
    test_rejects_urls_outside_the_sec_archive()
    test_rejects_unknown_form_tool_and_missing_arguments()
    test_outline_lists_sections()
    test_reading_in_pieces_gives_back_the_whole_section()
    test_unknown_section_lists_the_real_ones()
    test_search_reports_section_and_exact_position()
    test_search_with_no_matches_says_so()
    print("All 7 checks passed.")
