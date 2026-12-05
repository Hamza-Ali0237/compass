from app.rag.retrieval import fuse, select_diverse
from app.rag.store import Match


def m(text, filename="a.md"):
    return Match(text=text, filename=filename, page=None, section=None, score=0.5)


def test_fuse_empty_pool():
    assert fuse([], "anything", 5, 60) == []


def test_fuse_returns_at_most_top_k():
    pool = [m(f"chunk {i}") for i in range(10)]
    assert len(fuse(pool, "chunk", 4, 60)) == 4


def test_fuse_lifts_an_exact_term_match_dense_ranked_last():
    pool = [m("general leave policy"), m("holiday rules apply"),
            m("travel booking steps"), m("form ZX99 must be filed")]
    fused = fuse(pool, "where is ZX99", 4, 60)
    order = [x.text for x in fused]
    assert order.index("form ZX99 must be filed") < order.index("holiday rules apply")
    assert order.index("form ZX99 must be filed") < order.index("travel booking steps")


def test_fuse_with_no_lexical_signal_keeps_dense_order():
    pool = [m("alpha"), m("beta"), m("gamma")]
    assert [x.text for x in fuse(pool, "zzz", 3, 60)] == ["alpha", "beta", "gamma"]


def ranked(*pairs):
    return [(m(f"{f}{i}", f), s) for i, (f, s) in enumerate(pairs)]


def test_select_diverse_caps_chunks_per_document():
    pool = ranked(("a", .9), ("a", .8), ("a", .7), ("b", .6), ("b", .5))
    picked = select_diverse(pool, top_k=4, per_document_cap=2)
    assert sorted(x.filename for x in picked) == ["a", "a", "b", "b"]


def test_select_diverse_backfills_when_cap_leaves_it_short():
    pool = ranked(("a", .9), ("a", .8), ("a", .7), ("a", .6))
    assert len(select_diverse(pool, top_k=4, per_document_cap=2)) == 4


def test_select_diverse_output_is_in_rerank_order():
    pool = ranked(("a", .9), ("a", .8), ("a", .7), ("b", .6))
    picked = select_diverse(pool, top_k=3, per_document_cap=2)
    assert [x.text for x in picked] == ["a0", "a1", "b3"]
