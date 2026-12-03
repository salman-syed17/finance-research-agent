"""Offline checks for figures, the calculator and data citations. No network needed.

Run:  python test_figures.py
"""

import calculator
import edgar
import facts
import tools

# Shaped like the SEC's companyconcept JSON.
REVENUE_NEW_TAG = {
    "units": {
        "USD": [
            # FY2024, first reported in the FY2024 10-K
            {"start": "2023-10-01", "end": "2024-09-28", "val": 391035000000, "accn": "0000320193-24-000123",
             "form": "10-K", "filed": "2024-11-01"},
            # FY2025, in the FY2025 10-K
            {"start": "2024-09-29", "end": "2025-09-27", "val": 416161000000, "accn": "0000320193-25-000079",
             "form": "10-K", "filed": "2025-10-31"},
            # FY2024 again as a comparison figure, restated, in the FY2025 10-K: the later filing should win
            {"start": "2023-10-01", "end": "2024-09-28", "val": 391036000000, "accn": "0000320193-25-000079",
             "form": "10-K", "filed": "2025-10-31"},
            # a single quarter and a nine-month stretch: not annual, must be ignored
            {"start": "2025-06-29", "end": "2025-09-27", "val": 102000000000, "accn": "0000320193-25-000079",
             "form": "10-K", "filed": "2025-10-31"},
            {"start": "2024-09-29", "end": "2025-06-28", "val": 314000000000, "accn": "0000320193-25-000050",
             "form": "10-Q", "filed": "2025-08-01"},
            # a quarter from a 10-Q
            {"start": "2025-03-30", "end": "2025-06-28", "val": 94000000000, "accn": "0000320193-25-000050",
             "form": "10-Q", "filed": "2025-08-01"},
            # not a number
            {"start": "2022-10-01", "end": "2023-09-30", "val": None, "form": "10-K", "filed": "2023-11-01"},
        ]
    }
}
REVENUE_OLD_TAG = {
    "units": {
        "USD": [
            {"start": "2022-10-01", "end": "2023-09-30", "val": 383285000000, "accn": "0000320193-23-000106",
             "form": "10-K", "filed": "2023-11-03"},
            # same period as in the new tag: the earlier-listed (new) tag should win, but this one is not listed
            {"start": "2023-10-01", "end": "2024-09-28", "val": 1, "accn": "x", "form": "10-K", "filed": "2023-01-01"},
        ]
    }
}
ASSETS = {
    "units": {
        "USD": [
            {"end": "2025-09-27", "val": 359241000000, "accn": "0000320193-25-000079", "form": "10-K",
             "filed": "2025-10-31"},
            {"end": "2025-06-28", "val": 331000000000, "accn": "0000320193-25-000050", "form": "10-Q",
             "filed": "2025-08-01"},
        ]
    }
}

CONCEPTS = {
    "RevenueFromContractWithCustomerExcludingAssessedTax": REVENUE_NEW_TAG,
    "Revenues": None,  # company never used this tag
    "SalesRevenueNet": REVENUE_OLD_TAG,
    "Assets": ASSETS,
}


def fake_edgar(test):
    saved = (edgar.get_concept, edgar.find_company)
    edgar.get_concept = lambda cik, tag, taxonomy="us-gaap": CONCEPTS.get(tag)
    edgar.find_company = lambda q: {"cik": "320193", "ticker": "AAPL", "name": "Apple Inc."}
    tools._known_facts.clear()
    tools._known_calcs.clear()
    tools._known_filings.clear()
    try:
        test()
    finally:
        edgar.get_concept, edgar.find_company = saved


def test_annual_selection_keeps_whole_years_and_latest_filing():
    rows = facts.select_facts(REVENUE_NEW_TAG, "revenue", "annual", "T")
    by_end = {r["period_end"]: r["value"] for r in rows}
    assert by_end == {"2024-09-28": 391036000000, "2025-09-27": 416161000000}


def test_quarterly_selection_uses_only_10q_quarters():
    rows = facts.select_facts(REVENUE_NEW_TAG, "revenue", "quarterly", "T")
    assert [(r["period_end"], r["value"]) for r in rows] == [("2025-06-28", 94000000000)]


def test_instant_metrics_need_no_start_date():
    rows = facts.select_facts(ASSETS, "total_assets", "annual", "Assets")
    assert [(r["period_end"], r["value"]) for r in rows] == [("2025-09-27", 359241000000)]


def test_tags_are_merged_across_a_tag_change():
    def run():
        rows = facts.get_metric("320193", "revenue", "annual", limit=5)
        assert [r["period_end"] for r in rows] == ["2025-09-27", "2024-09-28", "2023-09-30"]
        assert rows[1]["value"] == 391036000000  # new tag wins over the old tag's value of 1
        assert rows[2]["tag"] == "SalesRevenueNet"
    fake_edgar(run)


def test_unknown_metric_and_period():
    for args in [("320193", "profit_margin"), ("320193", "revenue", "weekly")]:
        try:
            facts.get_metric(*args)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_format_value():
    assert facts.format_value(416161000000, "USD") == "$416,161 million"
    assert facts.format_value(-3000000, "USD") == "-$3 million"
    assert facts.format_value(950000, "USD") == "$950,000"
    assert facts.format_value(6.08, "USD/shares") == "$6.08 per share"


def test_calculator():
    assert round(calculator.calculate("percent_change", [391035, 416161])[0], 2) == 6.43
    assert round(calculator.calculate("margin_percent", [93, 391])[0], 2) == 23.79
    assert calculator.calculate("difference", [10, 4]) == (6, "amount")
    assert calculator.calculate("sum", [1, 2, 3]) == (6, "amount")
    assert round(calculator.calculate("cagr_percent", [100, 121, 2])[0], 6) == 10.0
    assert round(calculator.calculate("percent_change", [-100, -50])[0]) == 50
    for op, vals in [("percent_change", [0, 5]), ("ratio", [1, 0]), ("cagr_percent", [-1, 2, 3]),
                     ("nope", [1, 2]), ("ratio", [1])]:
        try:
            calculator.calculate(op, vals)
        except ValueError:
            continue
        raise AssertionError(f"{op} should have failed")


def test_get_financial_data_tool_registers_facts():
    def run():
        result = tools.run_tool("get_financial_data", {"ticker": "AAPL", "metric": "revenue"})
        first = result["figures"][0]
        assert first["fact_id"] == "AAPL|revenue|annual|2025-09-27"
        assert first["display"] == "$416,161 million"
        assert first["fact_id"] in tools._known_facts
        assert "error" in tools.run_tool("get_financial_data", {"ticker": "AAPL", "metric": "bogus"})
    fake_edgar(run)


def test_calculate_tool_uses_fact_ids_and_checks_units():
    def run():
        tools.run_tool("get_financial_data", {"ticker": "AAPL", "metric": "revenue"})
        result = tools.run_tool(
            "calculate",
            {"operation": "percent_change",
             "inputs": ["AAPL|revenue|annual|2024-09-28", "AAPL|revenue|annual|2025-09-27"]},
        )
        assert result["calc_id"] == "C1"
        assert result["display"] == "6.43%"
        bad = tools.run_tool("calculate", {"operation": "ratio", "inputs": ["nope", 2]})
        assert "error" in bad
        tools._known_facts["EPS"] = {**tools._known_facts["AAPL|revenue|annual|2025-09-27"], "unit": "USD/shares"}
        mixed = tools.run_tool("calculate", {"operation": "ratio", "inputs": ["EPS", "AAPL|revenue|annual|2025-09-27"]})
        assert "different units" in mixed["error"]
    fake_edgar(run)


def test_submit_answer_accepts_data_and_calculation_citations():
    def run():
        tools.run_tool("get_financial_data", {"ticker": "AAPL", "metric": "revenue"})
        calc = tools.run_tool(
            "calculate",
            {"operation": "percent_change",
             "inputs": ["AAPL|revenue|annual|2024-09-28", "AAPL|revenue|annual|2025-09-27"]},
        )
        result = tools.run_tool(
            "submit_answer",
            {
                "answer": "Revenue was $416,161 million [1], up 6.43% [2].",
                "answer_status": "supported",
                "citations": [
                    {"id": 1, "kind": "data", "fact_id": "AAPL|revenue|annual|2025-09-27"},
                    {"id": 2, "kind": "calculation", "calc_id": calc["calc_id"]},
                ],
            },
        )
        assert result["accepted"], result
        text = result["rendered"]
        assert "XBRL tag RevenueFromContractWithCustomerExcludingAssessedTax" in text
        assert "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/" in text
        assert "Calculated by code: percent_change" in text and "6.43%" in text

        fake = tools.run_tool(
            "submit_answer",
            {"answer": "Revenue was huge [1].", "answer_status": "supported",
             "citations": [{"id": 1, "kind": "data", "fact_id": "AAPL|revenue|annual|1999-01-01"}]},
        )
        assert not fake["accepted"] and "get_financial_data" in fake["problems"][0]
        fake = tools.run_tool(
            "submit_answer",
            {"answer": "Up [1].", "answer_status": "supported",
             "citations": [{"id": 1, "kind": "calculation", "calc_id": "C99"}]},
        )
        assert not fake["accepted"]
        odd = tools.run_tool(
            "submit_answer",
            {"answer": "Up [1].", "answer_status": "supported", "citations": [{"id": 1, "kind": "vibes"}]},
        )
        assert not odd["accepted"]
    fake_edgar(run)


def test_a_figure_can_be_cited_twice():
    def run():
        tools.run_tool("get_financial_data", {"ticker": "AAPL", "metric": "revenue"})
        result = tools.run_tool(
            "submit_answer",
            {"answer": "Revenue was $416,161 million [1]. Again, $416,161 million [1].", "answer_status": "supported",
             "citations": [{"id": 1, "kind": "data", "fact_id": "AAPL|revenue|annual|2025-09-27"}]},
        )
        assert result["accepted"], result
    fake_edgar(run)


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    for test in TESTS:
        test()
    print(f"All {len(TESTS)} checks passed.")
