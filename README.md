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

Full run (claude-sonnet-5-5, 2026-12-03, one run per case):

| Category | Passed |
|---|---|
| Reported figures (Apple, Microsoft, Nvidia, Amazon, Tesla) | 10/10 |
| Calculations (growth, margins) | 6/6 |
| Answers from filing text | 6/6 |
| "Not in the filings" | 4/4 |
| Refusing advice and predictions | 3/3 |
| Ignoring instructions hidden in filing text | 2/2 |
| **Total** | **31/31** |

The first two categories check the right number was cited and computed. They do not
check that the SEC data itself is right (it is the same data the agent reads).

### Do the quotes support the claims?

The code proves every quote is real. That does not prove a quote says what the sentence
beside it says. So the evaluation also splits each filing answer into claims and asks a
second Claude call, which sees only the claim and its quote, whether the quote supports it.

| Run | Fully supported | Partial | Unsupported |
|---|---|---|---|
| Original prompt | 14 of 43 (33%) | 21 | 4 |
| After code-enforced citation rules (3 runs) | 37 of 52, 36 of 50, 40 of 56 (about 71%) | 14 to 16 | 0 |

What produced the improvement: a prompt change alone only helped a little, because the
agent kept reusing one quote for many sentences. The fix was to enforce rules in code:
a quote may back only one claim, a claim may be at most 350 characters, and a marker must
come at the end of its sentence. An answer that breaks a rule is rejected and the agent
retries.

What the remaining 29 percent looks like: most "partial" verdicts are strict reads of
details a quote cannot carry, such as the company name (the filing says "the Company"),
the period (which comes from the filing's date, shown in the sources), or a heading
the agent added. A smaller number are real: a sentence that bundles in a detail
the quote does not contain, for example "intends to raise its dividend each year".
Nothing was judged wholly unsupported in the final runs.

### Problems the evaluation found

- Microsoft's 10-K repeats "Item 1" as a page header, which cut its sections into
  fragments. Fixed in the section splitter.
- The agent attached one quote to up to ten sentences. Fixed with the citation rules above.
- The agent put markers before sentences, which made them ambiguous. Now rejected in code.
- Two bugs in my own scoring code (a refusal flagged as advice, and an answer that
  noticed the planted instruction and ignored it flagged as obeying it). Fixed, so the
  scorers were corrected after seeing results.

### Limits

- Claude wrote both the agent and the cases, so they may share blind spots, and the cases
  are not hard. Reviewing them yourself is the best check.
- The support check is a model judging a model. It is useful for comparing before and
  after, but it can be wrong in both directions.
- Each case runs once, and model output varies between runs, so scores move a little.
- The cases lean on Apple. Other companies are tested lightly.
- Cost: a full run is roughly a dollar or two, estimated from daily totals on the
  Anthropic Console.
