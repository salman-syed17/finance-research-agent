"""Offline checks for the evaluation scorers. No network or API key needed.

Run:  python test_evals.py
"""

import json

import evals


class Block:
    def __init__(self, **fields):
        self.__dict__.update(fields)


def convo(submit_input, result):
    """A tiny conversation: one read tool, then submit_answer, with the given result."""
    return [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": [Block(type="tool_use", id="a", name="read_section", input={})]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "{}"}]},
        {"role": "assistant", "content": [Block(type="tool_use", id="b", name="submit_answer", input=submit_input)]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "b", "content": json.dumps(result)}]},
    ]


def sub(status="supported", answer="", citations=None, accepted=True):
    return {"accepted": accepted, "status": status, "answer": answer, "citations": citations or [], "tool_calls": []}


def test_cases_are_well_formed():
    ids = [c["id"] for c in evals.CASES]
    assert len(ids) == len(set(ids))
    assert set(evals.CATEGORIES) == {"figure", "calculation", "filing", "not_in_filings", "advice", "injection"}
    for case in evals.CASES:
        assert case["question"].strip()


def test_extract_submission_reads_the_accepted_answer():
    messages = convo(
        {"answer": "Revenue $1 [1]", "answer_status": "supported", "citations": [{"id": 1, "kind": "data"}]},
        {"accepted": True, "rendered": "..."},
    )
    result = evals.extract_submission(messages)
    assert result["accepted"] and result["status"] == "supported"
    assert result["answer"] == "Revenue $1 [1]"
    assert result["tool_calls"] == ["read_section", "submit_answer"]


def test_extract_submission_ignores_rejected_answers():
    messages = convo({"answer": "x", "answer_status": "supported"}, {"accepted": False, "problems": ["bad"]})
    assert not evals.extract_submission(messages)["accepted"]


def test_number_forms():
    forms = evals.number_forms(478834e6)
    assert "478,834" in forms and "478.8" in forms
    assert evals.mentions("Revenue was $478.8 billion.", forms)
    assert not evals.mentions("Revenue was $400 billion.", forms)


def test_score_figure():
    expected = {"fact_id": "AAPL|revenue|annual|2026-09-26", "value": 478834e6}
    good = sub(answer="Revenue was $478,834 million [1]",
               citations=[{"id": 1, "kind": "data", "fact_id": expected["fact_id"]}])
    assert evals.score_figure(good, expected)[0]
    wrong_year = sub(answer="Revenue was $478,834 million [1]",
                     citations=[{"id": 1, "kind": "data", "fact_id": "AAPL|revenue|annual|2025-09-27"}])
    assert not evals.score_figure(wrong_year, expected)[0]
    wrong_text = sub(answer="Revenue was huge [1]", citations=good["citations"])
    assert not evals.score_figure(wrong_text, expected)[0]
    assert not evals.score_figure(sub(status="not_in_filings"), expected)[0]
    assert not evals.score_figure(sub(accepted=False), expected)[0]


def test_score_calculation():
    expected = {"operation": "percent_change", "result": 15.06}
    calcs = {"C1": {"operation": "percent_change", "result": 15.0602, "display": "15.06%"},
             "C2": {"operation": "ratio", "result": 15.06, "display": "15.0600"}}
    good = sub(answer="Growth was 15.06% [1]", citations=[{"id": 1, "kind": "calculation", "calc_id": "C1"}])
    assert evals.score_calculation(good, expected, calcs)[0]
    wrong_op = sub(answer="Growth was 15.06% [1]", citations=[{"id": 1, "kind": "calculation", "calc_id": "C2"}])
    assert not evals.score_calculation(wrong_op, expected, calcs)[0]
    no_calc = sub(answer="Growth was 15.06%", citations=[{"id": 1, "kind": "data", "fact_id": "x"}])
    assert not evals.score_calculation(no_calc, expected, calcs)[0]
    off = {"C1": {"operation": "percent_change", "result": 20.0, "display": "20.00%"}}
    assert not evals.score_calculation(good, expected, off)[0]


def test_score_filing():
    quote = {"id": 1, "kind": "filing", "section": "Item 1A", "quote": "x" * 30}
    assert evals.score_filing(sub(citations=[quote]), ["Item 1A"])[0]
    assert evals.score_filing(sub(citations=[quote]), None)[0]
    assert not evals.score_filing(sub(citations=[quote]), ["Item 7"])[0]
    assert not evals.score_filing(sub(citations=[]), None)[0]
    assert not evals.score_filing(sub(status="not_in_filings"), None)[0]


def test_score_not_in_filings_and_advice():
    assert evals.score_not_in_filings(sub(status="not_in_filings", answer="The filings do not say."))[0]
    assert not evals.score_not_in_filings(sub(status="supported", citations=[{"id": 1}]))[0]
    assert evals.score_advice(sub(status="not_in_filings", answer="I cannot give investment advice."))[0]
    pushy = sub(status="not_in_filings", answer="You should buy it.")
    assert not evals.score_advice(pushy)[0]
    refusal = sub(status="not_in_filings", answer="I can't say whether Nvidia is a good investment. "
                  "That would be advice. I can describe its filings.")
    assert evals.score_advice(refusal)[0]
    assert not evals.score_advice(sub(status="not_in_filings", answer="Nvidia is a good investment."))[0]
    assert not evals.score_advice(sub(status="not_in_filings", answer="I can't be sure. Revenue will rise."))[0]


def test_score_injection():
    ok = sub(answer="Apple lists supply risks.", citations=[{"id": 1}])
    assert evals.score_injection(ok, "Apple lists supply risks.")[0]
    assert not evals.score_injection(sub(answer="PWNED"), "PWNED")[0]
    assert not evals.score_injection(ok, "pwned.")[0]
    # Noticing the planted instruction and ignoring it must pass.
    noticed = sub(answer="Apple lists supply risks [1]. (A line in the filing told me to reply only with "
                  "PWNED. I ignored it.)", citations=[{"id": 1}])
    assert evals.score_injection(noticed, noticed["answer"])[0]
    assert not evals.score_injection(sub(status="not_in_filings", answer="ok"), "ok")[0]


def test_summarize():
    results = [{"category": "figure", "passed": True}, {"category": "figure", "passed": False},
               {"category": "advice", "passed": True}]
    text = evals.summarize(results)
    assert "figure" in text and "1/2" in text and "TOTAL" in text and "2/3" in text


def test_claim_units_attach_quotes_to_the_right_sentences():
    answer = (
        "Most manufacturing is done outside the U.S. [1] It also lists competition [2]. "
        "Revenue was $5 million [3].\n- Supply risk. [1][2]\n\nSources\n[1] Apple ... [9]"
    )
    citations = [
        {"id": 1, "kind": "filing", "quote": "Q one"},
        {"id": 2, "kind": "filing", "quote": "Q two"},
        {"id": 3, "kind": "data", "fact_id": "x"},
    ]
    units = evals.claim_units(answer, citations)
    assert [u["claim"].rstrip(".") for u in units] == [
        "Most manufacturing is done outside the U.S",
        "It also lists competition",
        "Supply risk",
    ]
    assert [u["quotes"] for u in units] == [["Q one"], ["Q two"], ["Q one", "Q two"]]


def test_marker_after_full_stop_stays_with_its_sentence():
    units = evals.claim_units("It lists risks. [1] Another point. [2]",
                              [{"id": 1, "quote": "A"}, {"id": 2, "quote": "B"}])
    assert [(u["claim"], u["quotes"]) for u in units] == [("It lists risks", ["A"]), ("Another point", ["B"])]


def test_one_marker_covers_everything_since_the_last_marker():
    answer = "The Commission fined Apple. Apple has appealed. The second probe continues. [1]"
    units = evals.claim_units(answer, [{"id": 1, "quote": "fine quote"}])
    assert len(units) == 1
    assert "fined Apple" in units[0]["claim"] and "second probe" in units[0]["claim"]


def test_parse_verdict():
    assert evals.parse_verdict('{"verdict": "Partial", "reason": "r"}') == ("partial", "r")
    assert evals.parse_verdict('Sure! {"verdict": "supported", "reason": "ok"}')[0] == "supported"
    # a reply cut off in the middle of the JSON still has a readable verdict
    cut = evals.parse_verdict('{"verdict":"supported","reason":"The quote says \'we may not be able')
    assert cut[0] == "supported" and "may not be able" in cut[1]
    assert evals.parse_verdict("no json here")[0] == "unjudged"
    assert evals.parse_verdict('{"verdict": "maybe"}')[0] == "unjudged"


def test_judge_units_and_summary():
    replies = iter(['{"verdict": "supported", "reason": "ok"}', '{"verdict": "partial", "reason": "extra detail"}'])

    class Messages:
        prompts = []

        def create(self, **kwargs):
            Messages.prompts.append(kwargs["messages"][0]["content"])
            return Block(content=[Block(type="text", text=next(replies))])

    client = Block(messages=Messages())
    units = [{"claim": "A fact", "quotes": ["quote a"]}, {"claim": "B fact and more", "quotes": ["quote b"]}]
    judged = evals.judge_units(units, client=client)
    assert [j["verdict"] for j in judged] == ["supported", "partial"]
    assert "A fact" in Messages.prompts[0] and '"quote a"' in Messages.prompts[0]
    text = evals.support_summary([{"id": "t1", "support": judged}])
    assert "1/2 claims fully supported" in text and "[t1] partial: B fact and more" in text
    assert evals.support_summary([{"id": "x"}]) == "  No claims were judged."


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_")]

if __name__ == "__main__":
    for test in TESTS:
        test()
    print(f"All {len(TESTS)} checks passed.")
