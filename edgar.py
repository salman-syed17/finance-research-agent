"""Look up US public companies and their filings on SEC EDGAR.

EDGAR is the SEC's free public database of company reports. It needs no API
key, but the SEC requires every request to carry a contact line (an app name
and an email address) and asks us to stay under 10 requests per second.

Try it:   python edgar.py AAPL
"""

import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
CONCEPT_URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{taxonomy}/{tag}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
DOCUMENT_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"

# The SEC allows 10 requests per second. Waiting this long between requests
# keeps us well under that.
MIN_SECONDS_BETWEEN_REQUESTS = 0.15

_last_request_time = 0.0
_tickers_cache = None


class EdgarError(Exception):
    """Something went wrong talking to EDGAR. The message is safe to show."""


def _user_agent():
    """The contact line the SEC requires, read from the .env file."""
    value = os.getenv("SEC_USER_AGENT", "").strip()
    if not value or "@" not in value:
        raise EdgarError(
            "SEC_USER_AGENT is missing or has no email address. Add a line like "
            "SEC_USER_AGENT=FinanceResearchAgent your-email@example.com to your "
            ".env file. The SEC requires a contact line on every request."
        )
    return value


def _get(url):
    """Fetch a page from the SEC, politely, and return the response."""
    global _last_request_time

    wait = MIN_SECONDS_BETWEEN_REQUESTS - (time.time() - _last_request_time)
    if wait > 0:
        time.sleep(wait)

    headers = {"User-Agent": _user_agent(), "Accept-Encoding": "gzip, deflate"}
    try:
        response = requests.get(url, headers=headers, timeout=20)
    except requests.RequestException as error:
        raise EdgarError(f"Could not reach SEC EDGAR: {error}")
    finally:
        _last_request_time = time.time()

    if response.status_code == 403:
        raise EdgarError(
            "The SEC refused the request (HTTP 403). Check that SEC_USER_AGENT "
            "in your .env file has an app name and a real email address."
        )
    if response.status_code == 429:
        raise EdgarError("The SEC says we are sending requests too fast (HTTP 429). Wait a minute and retry.")
    if response.status_code == 404:
        raise EdgarError(f"EDGAR has no page at {url} (HTTP 404).")
    if not response.ok:
        raise EdgarError(f"The SEC returned HTTP {response.status_code} for {url}.")
    return response


def _get_json(url):
    """Fetch a JSON page from the SEC."""
    response = _get(url)
    try:
        return response.json()
    except ValueError:
        raise EdgarError(f"The SEC returned something that was not JSON for {url}.")


def get_document(url):
    """Fetch a filing document (a web page) and return its HTML as text."""
    return _get(url).content.decode("utf-8", errors="replace")


def _load_tickers():
    """The SEC's list of every ticker and company name (downloaded once)."""
    global _tickers_cache
    if _tickers_cache is None:
        _tickers_cache = _get_json(TICKERS_URL)
    return _tickers_cache


def find_company(query):
    """Turn a ticker (AAPL) into {"cik", "ticker", "name"}.

    If the ticker is not found, the error suggests companies with a similar name.
    """
    query = query.strip()
    if not query:
        raise EdgarError("Give me a ticker, like AAPL.")

    entries = list(_load_tickers().values())

    for entry in entries:
        if entry["ticker"].upper() == query.upper():
            return {"cik": int(entry["cik_str"]), "ticker": entry["ticker"], "name": entry["title"]}

    similar = [e for e in entries if query.lower() in e["title"].lower()][:5]
    message = f"No company found with the ticker '{query}'."
    if similar:
        options = ", ".join(f"{e['title']} ({e['ticker']})" for e in similar)
        message += f" Did you mean: {options}?"
    raise EdgarError(message)


def parse_recent_filings(data, cik, forms=("10-K", "10-Q"), limit=5):
    """Pick the filings we care about out of the SEC's 'submissions' page.

    The SEC stores filings as parallel lists (one list of dates, one of form
    types, and so on), newest first. This zips them into one dict per filing.
    """
    try:
        recent = data["filings"]["recent"]
        rows = zip(
            recent["form"],
            recent["filingDate"],
            recent["reportDate"],
            recent["accessionNumber"],
            recent["primaryDocument"],
        )
    except (KeyError, TypeError):
        raise EdgarError("The SEC's filing list had an unexpected shape, so I could not read it.")

    filings = []
    for form, filing_date, report_date, accession, document in rows:
        if form not in forms:
            continue
        filings.append(
            {
                "form": form,
                "filing_date": filing_date,
                "period_end": report_date,
                "accession": accession,
                "url": DOCUMENT_URL.format(
                    cik=int(cik),
                    accession=accession.replace("-", ""),
                    document=document,
                ),
            }
        )
        if len(filings) >= limit:
            break
    return filings


def list_filings(cik, forms=("10-K", "10-Q"), limit=5):
    """The company's most recent filings of the given types, newest first."""
    data = _get_json(SUBMISSIONS_URL.format(cik=int(cik)))
    return parse_recent_filings(data, cik, forms, limit)


def get_concept(cik, tag, taxonomy="us-gaap"):
    """All the values a company has reported for one XBRL tag, or None.

    XBRL is the machine-readable layer of a filing: every number in the
    financial statements is tagged (for example "Assets"). A company that
    never used the tag gets a 404 from the SEC, which we turn into None.
    """
    try:
        return _get_json(CONCEPT_URL.format(cik=int(cik), taxonomy=taxonomy, tag=tag))
    except EdgarError as error:
        if "HTTP 404" in str(error):
            return None
        raise


def main():
    if len(sys.argv) != 2:
        print("Usage: python edgar.py TICKER   (for example: python edgar.py AAPL)")
        return

    try:
        company = find_company(sys.argv[1])
        filings = list_filings(company["cik"])
    except EdgarError as error:
        print(f"FAILED: {error}")
        return

    print(f"{company['name']} ({company['ticker']}), CIK {company['cik']}")
    if not filings:
        print("No recent 10-K or 10-Q filings found.")
    for filing in filings:
        print(f"  {filing['form']:<5} filed {filing['filing_date']}  period ending {filing['period_end']}")
        print(f"        {filing['url']}")


if __name__ == "__main__":
    main()
