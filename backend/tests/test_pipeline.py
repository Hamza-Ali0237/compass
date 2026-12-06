from app.config import settings
from app.rag import pipeline
from app.rag.pipeline import NO_ANSWER

SID = "s1"
DOC = "Remote work needs manager approval."


def setup_doc(name="policy.md", text=DOC):
    pipeline.ingest(SID, name, text.encode())


def test_cosine_pregate_refuses_without_reranker_or_llm(fake_llm, fake_rerank):
    setup_doc()
    out = pipeline.answer(SID, "quantum entanglement of photons")
    assert out.answer == NO_ANSWER and not out.grounded and out.citations == []
    assert fake_rerank.calls == 0 and fake_llm.calls == []


def test_rerank_gate_refuses_without_calling_the_llm(fake_llm, fake_rerank):
    setup_doc()
    fake_rerank.score = 0.1
    out = pipeline.answer(SID, "remote work approval")
    assert out.answer == NO_ANSWER and not out.grounded
    assert fake_rerank.calls == 1 and fake_llm.calls == []


def test_rerank_score_exactly_at_threshold_passes(fake_llm, fake_rerank):
    setup_doc()
    fake_rerank.score = settings.rerank_threshold
    out = pipeline.answer(SID, "remote work approval")
    assert out.grounded and len(fake_llm.calls) == 1


def test_grounded_answer_carries_citation_to_source(fake_llm):
    setup_doc()
    fake_llm.reply = "Approval is needed [1]."
    out = pipeline.answer(SID, "remote work approval")
    assert out.grounded
    assert [c.filename for c in out.citations] == ["policy.md"]
    assert out.citations[0].id == 1


def test_answer_with_no_citation_is_not_grounded(fake_llm):
    setup_doc()
    fake_llm.reply = "We do not know based on the provided documents."
    out = pipeline.answer(SID, "remote work approval")
    assert not out.grounded and out.citations == []


def test_out_of_range_citation_is_ignored(fake_llm):
    setup_doc()
    fake_llm.reply = "See [1] and also [9]."
    out = pipeline.answer(SID, "remote work approval")
    assert [c.id for c in out.citations] == [1]


def test_fullwidth_brackets_are_normalised(fake_llm):
    setup_doc()
    fake_llm.reply = "Approval is needed 【1】."
    out = pipeline.answer(SID, "remote work approval")
    assert "[1]" in out.answer and out.grounded


def test_section_heading_reaches_the_citation(fake_llm):
    setup_doc("handbook.md", "# Remote work\nRemote work needs manager approval.")
    fake_llm.reply = "Yes [1]."
    out = pipeline.answer(SID, "remote work approval")
    assert out.citations[0].section == "Remote work"


def test_no_history_means_no_rewrite_and_no_interpreted_question(fake_llm):
    setup_doc()
    out = pipeline.answer(SID, "remote work approval")
    assert out.interpreted_question is None
    assert len(fake_llm.calls) == 1


def test_followup_is_rewritten_and_surfaced(fake_llm):
    setup_doc()

    def reply(kwargs):
        if kwargs["messages"][0]["content"].startswith("You rewrite"):
            return "Does remote work need manager approval for contractors?"
        return "Yes [1]."

    fake_llm.reply = reply
    history = [{"user": "remote work approval?", "assistant": "Yes [1]."}]
    out = pipeline.answer(SID, "what about contractors?", history)
    assert out.interpreted_question == (
        "Does remote work need manager approval for contractors?"
    )
    assert len(fake_llm.calls) == 2


def test_rewrite_that_changes_nothing_is_not_surfaced(fake_llm):
    setup_doc()
    fake_llm.reply = lambda kw: (
        "remote work approval" if kw["messages"][0]["content"].startswith("You rewrite")
        else "Yes [1]."
    )
    history = [{"user": "hi", "assistant": "hello"}]
    out = pipeline.answer(SID, "Remote work approval", history)
    assert out.interpreted_question is None


# --- explicit refusals are not grounded, even when they cite -----------------

def test_refusal_that_cites_a_source_is_not_grounded(fake_llm):
    setup_doc()
    fake_llm.reply = "I do not know the phone number based on the provided documents. [1]"
    out = pipeline.answer(SID, "remote work approval")
    assert out.grounded is False
    assert out.citations == []
    assert "[1]" not in out.answer


def test_refusal_keeps_its_wording(fake_llm):
    setup_doc()
    fake_llm.reply = "The documents do not say how many days [1]. Nothing else applies."
    out = pipeline.answer(SID, "remote work approval")
    assert out.answer.startswith("The documents do not say how many days")
    assert out.grounded is False


def test_do_not_know_later_in_the_text_stays_grounded(fake_llm):
    setup_doc()
    fake_llm.reply = (
        "Remote work needs manager approval [1]. "
        "I do not know whether contractors are covered."
    )
    out = pipeline.answer(SID, "remote work approval")
    assert out.grounded is True
    assert [c.id for c in out.citations] == [1]
    assert "[1]" in out.answer


def test_partial_answer_that_leads_with_the_fact_stays_grounded(fake_llm):
    setup_doc()
    fake_llm.reply = (
        "You may take up to 4 hours for a blood donation [1]. "
        "The policies do not mention plasma."
    )
    out = pipeline.answer(SID, "remote work approval")
    assert out.grounded is True and len(out.citations) == 1
