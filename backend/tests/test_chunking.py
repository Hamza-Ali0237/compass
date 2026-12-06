from app.rag.chunking import chunk_pages


def test_empty_and_whitespace_pages_give_no_chunks():
    assert chunk_pages([(1, ""), (2, "   \n\n ")], 100, 10) == []


def test_short_text_is_one_chunk():
    chunks = chunk_pages([(1, "A short note.")], 100, 10)
    assert [c.text for c in chunks] == ["A short note."]


def test_no_chunk_exceeds_size():
    text = " ".join(f"word{i}" for i in range(400))
    chunks = chunk_pages([(None, text)], 120, 20)
    assert len(chunks) > 1
    assert all(len(c.text) <= 120 for c in chunks)


def test_unbroken_string_is_hard_split():
    chunks = chunk_pages([(None, "x" * 1000)], 100, 0)
    assert len(chunks) == 10
    assert all(len(c.text) <= 100 for c in chunks)


def test_overlap_is_carried_between_neighbours():
    paras = "\n\n".join(f"Paragraph {i} " + "filler " * 10 for i in range(6))
    chunks = chunk_pages([(None, paras)], 150, 30)
    assert len(chunks) > 1
    tail = chunks[0].text[-30:]
    assert tail in chunks[1].text


def test_overlap_larger_than_size_terminates():
    chunks = chunk_pages([(None, "y" * 500)], 50, 80)
    assert chunks and all(len(c.text) <= 50 for c in chunks)


def test_heading_becomes_section_and_is_not_straddled():
    text = "# Intro\nHello there.\n\n## Leave\nTwenty days of leave.\n"
    chunks = chunk_pages([(None, text)], 500, 50)
    assert [c.section for c in chunks] == ["Intro", "Leave"]
    assert "Twenty days" not in chunks[0].text


def test_text_before_first_heading_has_no_section():
    chunks = chunk_pages([(None, "Preamble.\n\n# Title\nBody.")], 500, 50)
    assert chunks[0].section is None
    assert chunks[1].section == "Title"


def test_page_numbers_are_preserved_and_indexes_are_sequential():
    chunks = chunk_pages([(1, "Page one."), (2, "Page two.")], 100, 10)
    assert [c.page for c in chunks] == [1, 2]
    assert [c.index for c in chunks] == [0, 1]
