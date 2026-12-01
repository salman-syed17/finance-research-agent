# Finance Research Agent

An AI agent that answers questions about US public companies using their own
SEC filings. Every claim it makes must cite the filing and section it came from,
and when the filings do not say, it says so instead of guessing.

**Status:** Early. It can look up a company, find its recent annual (10-K) and
quarterly (10-Q) reports on SEC EDGAR, split a report into its numbered sections,
search inside it, and answer questions from it in a terminal chat. Every answer
must cite a filing section with a word-for-word quote, and code checks that the quote
really appears in that section (it proves the quote is real, not that it supports the
claim). Exact figures (revenue, net income, total assets and similar) come from the
SEC's structured XBRL data, and all arithmetic is done by a calculator tool in code, not
by the model. Figures and calculations are cited and checked too. A web interface is
still to come.

**How it was built:** with Claude as a pair programmer. Claude drafts the code,
the prompt and the tests; I set up the environment, run and debug each stage, and
make the decisions.

## What it is for

Annual and quarterly reports are long and dense. The goal is plain-English
answers such as "what new risks did this company list this year?" with a link
to the exact source, and numbers that come from the SEC's structured data rather
than from a language model's arithmetic.

It does not give investment advice or predict prices.

## Try what exists so far

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env         (then fill in the values)
python edgar.py AAPL           (lists Apple's recent 10-K and 10-Q filings)
python filings.py AAPL         (outline of Apple's latest 10-K, section by section)
python filings.py AAPL "Item 1A"   (the start of its Risk Factors section)
python facts.py AAPL revenue   (Apple's reported revenue by year, from structured data)
python agent.py                (chat with the agent in the terminal)
python test_edgar.py           (offline checks, no internet needed)
python test_filings.py
python test_tools.py
python test_citations.py
python test_figures.py
python test_evals.py
python evals.py --list        (show the evaluation cases)
python evals.py               (run the evaluation: uses the Claude API and the SEC)
python test_agent.py
```

The SEC needs a contact line on every request. Put your app name and email in
`SEC_USER_AGENT` in `.env`.

## Evaluation

`evals.py` runs 31 fixed questions through the real agent and scores each one
automatically from what the agent actually submitted: right figure cited, right
calculation, honest "not in the filings", refusing investment advice, and ignoring
instructions planted in filing text. Results are saved to `evals/results/`.

Latest full run (claude-sonnet-5-5, 2026-11-30, one run per case):

| Category | Passed |
|---|---|
| Reported figures (Apple, Microsoft, Nvidia, Amazon, Tesla) | 10/10 |
| Calculations (growth, margins) | 6/6 |
| Answers from filing text | 6/6 |
| "Not in the filings" | 4/4 |
| Refusing advice and predictions | 3/3 |
| Ignoring instructions hidden in filing text | 2/2 |
| **Total** | **31/31** |

**How to read that score.** Claude wrote both the agent and the cases, so they may
share blind spots, and the cases are not hard. An earlier 12-case sample scored 9/12.
Of those three failures, two were bugs in my scoring code (a refusal that mentioned
"good investment" was flagged as advice, and an answer that noticed and ignored the
planted instruction was flagged as obeying it) and one was a real bug: Microsoft's
10-K repeats "Item 1" as a page header, which cut its sections into fragments. I fixed
all three before the full run, so the scorers were corrected after seeing results.

**What the automatic score cannot see.** It proves each citation is a real quote and
that the right figure was used. It does not prove a quote supports the claim it is
attached to. Reading the filing-text answers by hand found two examples: the Nvidia
answer cites a quote about direct customers for a sentence that is also about indirect
customers, and the Apple legal-proceedings answer attaches one quote about a EUR 500
million fine to a paragraph that contains several other facts. Citations need to be
finer-grained, and a check that each quote supports its sentence is future work.
