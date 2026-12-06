from app.rag.conversation import rewrite_query

HISTORY = [{"user": "How much leave do we get?", "assistant": "Twenty days [1]."}]


def test_no_history_skips_the_model(fake_llm):
    assert rewrite_query([], "and sick leave?") == "and sick leave?"
    assert fake_llm.calls == []


def test_history_triggers_a_rewrite_at_low_reasoning_effort(fake_llm):
    fake_llm.reply = "How many sick days do we get?"
    assert rewrite_query(HISTORY, "and sick leave?") == "How many sick days do we get?"
    assert fake_llm.calls[0]["reasoning_effort"] == "low"


def test_wrapping_quotes_are_stripped(fake_llm):
    fake_llm.reply = '  "How many sick days do we get?"  '
    assert rewrite_query(HISTORY, "and sick leave?") == "How many sick days do we get?"


def test_model_failure_falls_back_to_the_original_question(fake_llm):
    fake_llm.error = RuntimeError("boom")
    assert rewrite_query(HISTORY, "and sick leave?") == "and sick leave?"


def test_empty_rewrite_falls_back(fake_llm):
    fake_llm.reply = '""'
    assert rewrite_query(HISTORY, "and sick leave?") == "and sick leave?"
