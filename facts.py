"""Exact financial figures from the SEC's structured (XBRL) data.

Every number in a company's financial statements is tagged in the filing,
and the SEC publishes those tagged values as JSON. Using them means the
agent reads a figure instead of hunting for it in table text.

Try it:   python facts.py AAPL revenue [annual|quarterly]
"""

import sys
from datetime import date

import edgar

# Plain-English metric names mapped to the XBRL tags companies use for them.
# Companies change tags over the years, so several tags can be listed; the
# first one that has a value for a period wins.
#   kind "duration": covers a stretch of time (revenue for a year)
#   kind "instant":  a snapshot on one day (total assets at year end)
METRICS = {
    "revenue": {
        "label": "Revenue (net sales)",
        "kind": "duration",
        "unit": "USD",
        "tags": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    },
    "gross_profit": {"label": "Gross profit", "kind": "duration", "unit": "USD", "tags": ["GrossProfit"]},
    "operating_income": {
        "label": "Operating income", "kind": "duration", "unit": "USD", "tags": ["OperatingIncomeLoss"],
    },
    "net_income": {"label": "Net income", "kind": "duration", "unit": "USD", "tags": ["NetIncomeLoss"]},
    "research_and_development": {
        "label": "Research and development expense", "kind": "duration", "unit": "USD",
        "tags": ["ResearchAndDevelopmentExpense"],
    },
    "operating_cash_flow": {
        "label": "Cash from operating activities", "kind": "duration", "unit": "USD",
        "tags": ["NetCashProvidedByUsedInOperatingActivities"],
    },
    "diluted_eps": {
        "label": "Diluted earnings per share", "kind": "duration", "unit": "USD/shares",
        "tags": ["EarningsPerShareDiluted"],
    },
    "total_assets": {"label": "Total assets", "kind": "instant", "unit": "USD", "tags": ["Assets"]},
    "total_liabilities": {"label": "Total liabilities", "kind": "instant", "unit": "USD", "tags": ["Liabilities"]},
    "cash": {
        "label": "Cash and cash equivalents", "kind": "instant", "unit": "USD",
        "tags": ["CashAndCashEquivalentsAtCarryingValue"],
    },
    "stockholders_equity": {
        "label": "Shareholders' equity", "kind": "instant", "unit": "USD", "tags": ["StockholdersEquity"],
    },
}

PERIODS = ("annual", "quarterly")

# A "year" is 350 to 380 days and a "quarter" is 80 to 100 days. Wide ranges
# because fiscal years are often 52 or 53 weeks rather than exactly 365 days.
DURATION_DAYS = {"annual": (350, 380), "quarterly": (80, 100)}
FORM_PREFIX = {"annual": "10-K", "quarterly": "10-Q"}


def format_value(value, unit):
    """A readable version of a figure. The exact value is always kept too."""
    if unit == "USD/shares":
        return f"${value:,.2f} per share"
    sign = "-" if value < 0 else ""
    amount = abs(value)
    if amount >= 1_000_000:
        return f"{sign}${amount / 1_000_000:,.0f} million"
    return f"{sign}${amount:,.0f}"


def _days(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def select_facts(concept, metric, period, tag):
    """Pick the right values out of one tag's raw data.

    The raw data lists every value ever reported, including the same period
    again as a comparison figure in later filings. We keep only values for
    whole years (or quarters) taken from 10-K (or 10-Q) filings, and when a
    period appears several times we keep the most recently filed value, which
    reflects any later restatement.
    """
    spec = METRICS[metric]
    best = {}
    for fact in concept.get("units", {}).get(spec["unit"], []):
        if not str(fact.get("form", "")).startswith(FORM_PREFIX[period]):
            continue
        end = fact.get("end")
        start = fact.get("start")
        if not end or not isinstance(fact.get("val"), (int, float)):
            continue
        if spec["kind"] == "duration":
            if not start:
                continue
            low, high = DURATION_DAYS[period]
            if not low <= _days(start, end) <= high:
                continue
        key = (start if spec["kind"] == "duration" else None, end)
        if key not in best or fact.get("filed", "") > best[key].get("filed", ""):
            best[key] = fact

    rows = []
    for (start, end), fact in best.items():
        rows.append(
            {
                "period_start": start,
                "period_end": end,
                "value": fact["val"],
                "unit": spec["unit"],
                "display": format_value(fact["val"], spec["unit"]),
                "form": fact["form"],
                "filed": fact.get("filed"),
                "accession": fact.get("accn"),
                "tag": tag,
            }
        )
    return rows


def get_metric(cik, metric, period="annual", limit=5):
    """The most recent values of a metric, newest period first."""
    if metric not in METRICS:
        raise ValueError(f"Unknown metric '{metric}'. Available: {', '.join(METRICS)}.")
    if period not in PERIODS:
        raise ValueError(f"period must be one of {', '.join(PERIODS)}.")

    by_end = {}
    for tag in METRICS[metric]["tags"]:
        concept = edgar.get_concept(cik, tag)
        if not concept:
            continue
        for row in select_facts(concept, metric, period, tag):
            # Tags are listed in priority order, so an earlier tag wins a tie.
            by_end.setdefault((row["period_start"], row["period_end"]), row)

    rows = sorted(by_end.values(), key=lambda r: r["period_end"], reverse=True)
    return rows[:limit]


def filing_index_url(cik, accession):
    """The SEC's page listing every document in one filing."""
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


def main():
    if len(sys.argv) not in (3, 4):
        print("Usage: python facts.py TICKER METRIC [annual|quarterly]")
        print("Metrics:", ", ".join(METRICS))
        return
    company = edgar.find_company(sys.argv[1])
    period = sys.argv[3] if len(sys.argv) == 4 else "annual"
    rows = get_metric(company["cik"], sys.argv[2], period)
    print(f"{company['name']} {sys.argv[2]} ({period})")
    for r in rows:
        span = f"{r['period_start']} to {r['period_end']}" if r["period_start"] else f"as of {r['period_end']}"
        print(f"  {span}: {r['display']}  ({r['value']})  {r['form']} filed {r['filed']}  {r['tag']}")
    if not rows:
        print("  No values found.")


if __name__ == "__main__":
    main()
