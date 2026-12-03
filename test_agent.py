"""Offline checks for the agent loop, using a pretend Claude. No API key needed.

Run:  python test_agent.py
"""

import json

import agent


class Block:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        content, stop_reason = self.responses.pop(0)
        return Block(content=content, stop_reason=stop_reason)


class FakeClient:
    def __init__(self, responses):
        self.messages = FakeMessages(responses)


def test_runs_a_tool_then_returns_the_answer():
    client = FakeClient(
        [
            ([Block(type="tool_use", id="t1", name="find_company", input={"ticker": "AAPL"})], "tool_use"),
            ([Block(type="text", text="Apple Inc. is a company.")], "end_turn"),
        ]
    )
    seen = []

    def fake_execute(name, tool_input):
        seen.append((name, tool_input))
        return {"name": "Apple Inc."}

    messages = [{"role": "user", "content": "Who is AAPL?"}]
    answer = agent.run_agent(messages, execute=fake_execute, client=client, verbose=False)

    assert answer == "Apple Inc. is a company."
    assert seen == [("find_company", {"ticker": "AAPL"})]
    tool_result = messages[2]["content"][0]
    assert tool_result["tool_use_id"] == "t1"
    assert json.loads(tool_result["content"]) == {"name": "Apple Inc."}


def test_stops_after_the_step_limit():
    forever = ([Block(type="tool_use", id="t", name="find_company", input={"ticker": "X"})], "tool_use")
    client = FakeClient([forever] * 10)
    original = agent.MAX_STEPS
    agent.MAX_STEPS = 3
    try:
        answer = agent.run_agent(
            [{"role": "user", "content": "loop"}],
            execute=lambda name, tool_input: {},
            client=client,
            verbose=False,
        )
    finally:
        agent.MAX_STEPS = original
    assert client.messages.calls == 3
    assert "ran out of steps" in answer


def _use(name, tool_input, tid="t"):
    return ([Block(type="tool_use", id=tid, name=name, input=tool_input)], "tool_use")


def _say(text):
    return ([Block(type="text", text=text)], "end_turn")


def test_accepted_submission_ends_the_loop():
    client = FakeClient(
        [
            _use("read_section", {"x": 1}, "a"),
            _use("submit_answer", {"answer": "Fact [1]."}, "b"),
            _say("should never be asked for"),
        ]
    )

    def execute(name, tool_input):
        if name == "submit_answer":
            return {"accepted": True, "rendered": "Fact [1].\n\nSources\n[1] ..."}
        return {"text": "..."}

    messages = [{"role": "user", "content": "q"}]
    answer = agent.run_agent(messages, execute=execute, client=client, verbose=False)
    assert answer.startswith("Fact [1].")
    assert client.messages.calls == 2
    assert messages[-1]["role"] == "assistant"
    roles = [m["role"] for m in messages]
    assert all(a != b for a, b in zip(roles, roles[1:]))


def test_plain_text_after_reading_triggers_a_reminder():
    client = FakeClient(
        [
            _use("read_section", {}, "a"),
            _say("plain answer"),
            _use("submit_answer", {"answer": "ok"}, "b"),
        ]
    )

    def execute(name, tool_input):
        return {"accepted": True, "rendered": "ok"} if name == "submit_answer" else {}

    messages = [{"role": "user", "content": "q"}]
    answer = agent.run_agent(messages, execute=execute, client=client, verbose=False)
    assert answer == "ok"
    assert "submit_answer" in messages[4]["content"]


def test_unchecked_text_is_labelled_after_reminders_run_out():
    client = FakeClient([_use("read_section", {}, "a")] + [_say("plain answer")] * 3)
    answer = agent.run_agent(
        [{"role": "user", "content": "q"}], execute=lambda n, i: {}, client=client, verbose=False
    )
    assert answer.startswith("(Unchecked")
    assert answer.endswith("plain answer")


def test_a_cut_off_tool_call_gets_an_error_result_not_a_reminder():
    client = FakeClient(
        [
            ([Block(type="tool_use", id="a", name="read_section", input={})], "tool_use"),
            ([Block(type="tool_use", id="b", name="submit_answer", input={})], "max_tokens"),
            _use("submit_answer", {"answer": "short"}, "c"),
        ]
    )

    def execute(name, tool_input):
        return {"accepted": True, "rendered": "short"} if name == "submit_answer" else {}

    messages = [{"role": "user", "content": "q"}]
    answer = agent.run_agent(messages, execute=execute, client=client, verbose=False)
    assert answer == "short"
    cut_off_result = messages[4]["content"][0]
    assert cut_off_result["tool_use_id"] == "b" and cut_off_result["is_error"]
    # every tool_use in the conversation is answered by a tool_result in the very next message
    for number, message in enumerate(messages[:-1]):
        content = message["content"]
        if message["role"] == "assistant" and isinstance(content, list):
            ids = [b.id for b in content if getattr(b, "type", "") == "tool_use"]
            if ids:
                reply = [r["tool_use_id"] for r in messages[number + 1]["content"]]
                assert ids == reply


def test_three_rejections_return_a_warning():
    bad = {"accepted": False, "problems": ["Citation [1]: quote not found."]}
    client = FakeClient([_use("submit_answer", {"answer": "Claim [1]."}, f"s{i}") for i in range(5)])
    answer = agent.run_agent(
        [{"role": "user", "content": "q"}], execute=lambda n, i: bad, client=client, verbose=False
    )
    assert client.messages.calls == 3
    assert "could not be verified" in answer
    assert "quote not found" in answer
    assert "Claim [1]." in answer


if __name__ == "__main__":
    test_runs_a_tool_then_returns_the_answer()
    test_stops_after_the_step_limit()
    test_accepted_submission_ends_the_loop()
    test_plain_text_after_reading_triggers_a_reminder()
    test_unchecked_text_is_labelled_after_reminders_run_out()
    test_a_cut_off_tool_call_gets_an_error_result_not_a_reminder()
    test_three_rejections_return_a_warning()
    print("All 7 checks passed.")
