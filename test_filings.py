"""Offline checks for the filing reader. No internet needed.

Run:  python test_filings.py
"""

from filings import html_to_text, split_sections

# A cut-down 10-K shaped like a real one: a table of contents that lists every
# item, hidden machine-readable tags, a sentence split across inline tags, and
# non-breaking spaces.
TENK_HTML = """
<html><body>
<div style="display:none"><ix:header>HIDDEN FACTS 12345</ix:header></div>
<p>PART I</p>
<table>
  <tr><td>Item 1.</td><td>Business</td><td>3</td></tr>
  <tr><td>Item 1A.</td><td>Risk Factors</td><td>5</td></tr>
  <tr><td>Item 7.</td><td>Management&#8217;s Discussion</td><td>20</td></tr>
</table>
<p>PART I</p>
<p>Item 1.&#160;&#160;Business</p>
<p>The Company designs <span>phones</span> and <span>laptops</span>.</p>
<p>Item 1A.&#160;&#160;Risk Factors</p>
<p>Demand could fall if <span>supply chains</span> are disrupted. See Item 7 for more.</p>
<p>Competition is intense and prices may drop.</p>
<p>Item 1B.&#160;&#160;Unresolved Staff Comments</p>
<p>None.</p>
<p>PART II</p>
<p>Item 7.&#160;&#160;Management&#8217;s Discussion and Analysis</p>
<p>Revenue grew because customers bought more devices.</p>
</body></html>
"""

TENQ_HTML = """
<html><body>
<p>PART I - FINANCIAL INFORMATION</p>
<p>Item 1. Financial Statements</p>
<p>Statements go here.</p>
<p>Item 2. Management's Discussion and Analysis</p>
<p>Quarterly revenue discussion goes here.</p>
<p>PART II - OTHER INFORMATION</p>
<p>Item 1A. Risk Factors</p>
<p>No material changes from the annual report.</p>
</body></html>
"""


def test_text_conversion_cleans_the_page():
    text = html_to_text(TENK_HTML)
    assert "HIDDEN FACTS" not in text
    assert "The Company designs phones and laptops." in text
    assert "\xa0" not in text
    assert "Item 1A. Risk Factors" in text


def test_finds_each_item_and_skips_the_table_of_contents():
    sections = split_sections(html_to_text(TENK_HTML), "10-K")
    assert list(sections) == ["Item 1", "Item 1A", "Item 1B", "Item 7"]
    risk = sections["Item 1A"]["text"]
    assert "Competition is intense" in risk
    assert "Unresolved Staff Comments" not in risk
    assert "Revenue grew" in sections["Item 7"]["text"]
    assert "Revenue grew" not in risk


def test_ten_q_labels_include_the_part():
    sections = split_sections(html_to_text(TENQ_HTML), "10-Q")
    assert list(sections) == ["Part I, Item 1", "Part I, Item 2", "Part II, Item 1A"]
    assert "Quarterly revenue" in sections["Part I, Item 2"]["text"]


def test_no_items_gives_an_empty_result():
    assert len(split_sections("Just a paragraph with no items.", "10-K")) == 0


def test_page_footers_are_removed():
    html = "<p>Real sentence.</p><p>Apple Inc. | 2026 Form 10-K | 5</p><p>Next sentence.</p>"
    assert html_to_text(html) == "Real sentence.\nNext sentence."


def test_running_page_headers_do_not_split_a_section():
    # Table of contents, then a real section whose pages each start with a bare "Item 1" header.
    text = "\n".join(
        [
            "Item 1. Business 3",
            "Item 1A. Risk Factors 9",
            "ITEM 1. BUSINESS",
            "Opening overview of the company.",
            "Item 1",
            "Second page about products.",
            "Item 1",
            "Third page about competition.",
            "ITEM 1A. RISK FACTORS",
            "Risk text.",
            "Item 1A",
            "More risk text.",
            "ITEM 1B. UNRESOLVED STAFF COMMENTS",
            "None.",
        ]
    )
    sections = split_sections(text, "10-K")
    business = sections["Item 1"]["text"]
    assert "Opening overview" in business and "Second page" in business and "Third page" in business
    assert sections["Item 1"]["heading"] == "ITEM 1. BUSINESS"
    assert "More risk text" in sections["Item 1A"]["text"] and "Risk text." in sections["Item 1A"]["text"]
    assert "Risk text." not in business


if __name__ == "__main__":
    test_text_conversion_cleans_the_page()
    test_running_page_headers_do_not_split_a_section()
    test_page_footers_are_removed()
    test_finds_each_item_and_skips_the_table_of_contents()
    test_ten_q_labels_include_the_part()
    test_no_items_gives_an_empty_result()
    print("All 6 checks passed.")
