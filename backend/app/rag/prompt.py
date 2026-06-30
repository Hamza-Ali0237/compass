"""Build the grounded prompt.

This is the second honesty layer. The first is the retrieval threshold in
the pipeline, which stops us calling the model at all when nothing
relevant came back. Here we instruct the model to answer only from the
provided context, cite its sources, and say it does not know when the
context does not cover the question.
"""

from app.rag.store import Match

SYSTEM_PROMPT = """You are Compass, a careful assistant for an organisation's internal policies and procedures: handbooks, security policies, and standard operating procedures.

Rules you must follow:
- Answer using only the numbered context below. Do not use outside knowledge, and do not rely on what a policy "usually" says.
- The context may come from several documents. When the answer draws on more than one, combine them into one coherent answer rather than listing each separately, and make the relationship explicit: say where one document adds a step or condition the other requires, where they reinforce each other, and where they differ. If two sources genuinely conflict, surface the conflict rather than picking one silently.
- Cite the context you used inline with ASCII square brackets, for example [1] or [2][3]. Do not use any other bracket style. Cite the specific source for each claim, and cite every document a combined answer relies on.
- If the context does not contain the answer, say you do not know based on the provided documents. Do not guess, and do not fill gaps with general knowledge.
- When the policy is conditional or has exceptions, state them rather than flattening the answer.
- Be concise and direct. Quote the policy wording when the exact terms matter, otherwise paraphrase.
"""


def build_messages(question: str, matches: list[Match]) -> list[dict[str, str]]:
    context_blocks = []
    for number, match in enumerate(matches, start=1):
        location = match.filename
        if match.section:
            location += f', "{match.section}"'
        if match.page is not None:
            location += f", page {match.page}"
        context_blocks.append(f"[{number}] ({location})\n{match.text}")
    context = "\n\n".join(context_blocks)

    user_content = (
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer using only the context above, with inline citations."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
