"""Offline checks for the filing-list parser. No internet needed.

Run:  python test_edgar.py
"""

from edgar import EdgarError, parse_recent_filings

SAMPLE = {
    "filings": {
        "recent": {
            "form": ["8-K", "10-Q", "4", "10-K", "10-Q", "10-Q"],
            "filingDate": ["2026-11-01", "2026-08-01", "2026-07-15", "2025-11-01", "2025-08-01", "2025-05-01"],
            "reportDate": ["", "2026-06-27", "", "2025-09-27", "2025-06-28", "2025-03-29"],
            "accessionNumber": [
                "0000320193-26-000100",
                "0000320193-26-000080",
                "0000320193-26-000070",
                "0000320193-25-000090",
                "0000320193-25-000060",
                "0000320193-25-000030",
            ],
            "primaryDocument": ["a.htm", "q3.htm", "f4.xml", "k.htm", "q3b.htm", "q2.htm"],
        }
    }
}


def test_keeps_only_10k_and_10q_newest_first():
    filings = parse_recent_filings(SAMPLE, cik=320193)
    assert [f["form"] for f in filings] == ["10-Q", "10-K", "10-Q", "10-Q"]
    assert filings[0]["filing_date"] == "2026-08-01"
    assert filings[0]["period_end"] == "2026-06-27"


def test_builds_the_filing_url():
    filings = parse_recent_filings(SAMPLE, cik=320193)
    assert filings[0]["url"] == (
        "https://www.sec.gov/Archives/edgar/data/320193/000032019326000080/q3.htm"
    )


def test_respects_limit_and_form_filter():
    only_annual = parse_recent_filings(SAMPLE, cik=320193, forms=("10-K",))
    assert len(only_annual) == 1 and only_annual[0]["form"] == "10-K"
    assert len(parse_recent_filings(SAMPLE, cik=320193, limit=2)) == 2


def test_bad_shape_gives_a_clear_error():
    try:
        parse_recent_filings({"unexpected": True}, cik=1)
    except EdgarError as error:
        assert "unexpected shape" in str(error)
    else:
        raise AssertionError("expected an EdgarError")


if __name__ == "__main__":
    test_keeps_only_10k_and_10q_newest_first()
    test_builds_the_filing_url()
    test_respects_limit_and_form_filter()
    test_bad_shape_gives_a_clear_error()
    print("All 4 checks passed.")
