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


if __name__ == "__main__":
    test_runs_a_tool_then_returns_the_answer()
    test_stops_after_the_step_limit()
    print("All 2 checks passed.")
