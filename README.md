# Finance Research Agent

An AI agent that answers questions about US public companies using their own
SEC filings. Every claim it makes must cite the filing and section it came from,
and when the filings do not say, it says so instead of guessing.

**Status:** Early. So far it can turn a ticker into a company and list its recent
annual (10-K) and quarterly (10-Q) reports from SEC EDGAR. The agent itself comes
next.

**How it was built:** with Claude as a pair programmer. Claude drafts the code,
the prompt and the tests; I set up the environment, run and debug each stage, and
make the decisions.

## What it is for

Annual and quarterly reports are long and dense. The goal is plain-English
answers such as "what new risks did this company list this year?" with a link
to the exact source, and numbers that come from the SEC's structured data rather
than from a language model's arithmetic.

It does not give investment advice or predict prices.

## Try the first piece

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env         (then fill in the values)
python edgar.py AAPL           (lists Apple's recent 10-K and 10-Q filings)
python test_edgar.py           (offline checks, no internet needed)
```

The SEC needs a contact line on every request. Put your app name and email in
`SEC_USER_AGENT` in `.env`.

## Roadmap

- [x] 1. Project setup and EDGAR lookup
- [ ] 2. Read filings and extract sections
- [ ] 3. The agent loop
- [ ] 4. Citations, and refusing to guess
- [ ] 5. Numbers from structured data and a calculator
- [ ] 6. Evaluation set
- [ ] 7. Web demo and write-up
