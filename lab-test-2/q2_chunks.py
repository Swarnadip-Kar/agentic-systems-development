"""Q2: retrieve chunks, not whole articles, then one grounded answer (Lab 8b).

Aider: ALLOWED for this question.

Lab 8b retrieved whole runbook articles. Here each article is cut into
small chunks of whole sentences, and retrieval ranks the chunks.

Part A (graded): implement chunk_article, retrieve_chunks and
answer_from_chunks. Hidden tests use their own runbooks and a fake
client, and check more cases than the examples below.

Part B (not graded, but required -- spend exactly 1 of your 5 live
calls here): run this file. It answers QUESTION with one live call.

Keep any code you use to try things out inside the
`if __name__ == "__main__":` block at the bottom.
"""
import json
import re
from pathlib import Path

from live_client import get_client

STOPWORDS = set(
    "a an the is are was were be and or to of for in on at with what should i do does it its "
    "has have how can before after them they their my our we you that this when only say says "
    "who whom somebody me am us about customer customers ticket tickets agent agents".split()
)

NOT_COVERED = "The runbook does not cover this."

ANSWER_SYSTEM = ("Answer the support agent's question using only the runbook excerpts given. "
                 "If the excerpts do not answer it, say that the runbook does not cover it.")

QUESTION = "Who handles refunds larger than my limit?"


def tokens(text):
    """Lowercase words and numbers in text, minus stopwords, as a set."""
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def load_runbook(path=Path(__file__).with_name("runbook.json")):
    return json.loads(Path(path).read_text())


def chunk_article(doc_id, text, max_words=20):
    """Cut `text` into chunks of whole sentences. Return a list of
    (chunk_id, chunk_text) pairs, chunk_id = f"{doc_id}#{i}" with i = 0, 1, ...

    - Sentences: split `text` after every ".", "!" or "?" that is followed
      by whitespace or ends the text. Strip each sentence; drop empty ones.
    - Words of a sentence = len(sentence.split()).
    - Build chunks greedily, in order: add the next sentence to the current
      chunk if the chunk's total words would stay <= max_words; otherwise
      start a new chunk with it. A single sentence longer than max_words
      is a chunk on its own.
    - chunk_text = the chunk's sentences joined with one space.
    - Empty or blank text gives [].
    """
    if not text.strip():
        return []

    # Split text into sentences
    sentences = re.split(r'(?<=[.!?])\s*', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    chunks = []
    current_chunk = []
    current_word_count = 0

    for sentence in sentences:
        sentence_word_count = len(sentence.split())
        if current_word_count + sentence_word_count > max_words and current_chunk:
            # Start a new chunk if adding the sentence exceeds max_words
            chunks.append((f"{doc_id}#{len(chunks)}", ' '.join(current_chunk)))
            current_chunk = []
            current_word_count = 0

        # Add the sentence to the current chunk
        current_chunk.append(sentence)
        current_word_count += sentence_word_count

    # Add the last chunk if there is one
    if current_chunk:
        chunks.append((f"{doc_id}#{len(chunks)}", ' '.join(current_chunk)))

    return chunks


def retrieve_chunks(query, runbook, max_words=20, k=3):
    """Return up to k chunk ids from all articles of `runbook` ({id: text}).

    Score a chunk = the number of words in tokens(query) that are also in
    tokens(chunk_text). Leave out chunks that score 0. Order by score,
    highest first; break ties by article id (alphabetical), then by chunk
    number (0, 1, 2, ... as numbers, so "#2" comes before "#10").
    At most 2 chunks from the same article may be returned: skip any
    further ones and keep going down the list. Return [] if k <= 0.
    """
    if k <= 0:
        return []

    query_tokens = tokens(query)
    scored_chunks = []

    for doc_id, text in runbook.items():
        chunks = chunk_article(doc_id, text, max_words)
        for chunk_id, chunk_text in chunks:
            chunk_tokens = tokens(chunk_text)
            score = len(query_tokens.intersection(chunk_tokens))
            if score > 0:
                scored_chunks.append((score, chunk_id, chunk_text))

    # Sort by score (descending), then by article id (ascending), then by chunk number (ascending)
    scored_chunks.sort(key=lambda x: (-x[0], x[1]))

    selected_chunks = []
    article_chunks_count = {}

    for score, chunk_id, chunk_text in scored_chunks:
        article_id = chunk_id.split('#')[0]
        if article_id not in article_chunks_count:
            article_chunks_count[article_id] = 0
        if article_chunks_count[article_id] < 2:
            selected_chunks.append(chunk_id)
            article_chunks_count[article_id] += 1
        if len(selected_chunks) == k:
            break

    return selected_chunks


def answer_from_chunks(question, client, runbook, max_words=20, k=3):
    """Return (chunk_ids, answer_text).

    chunk_ids = retrieve_chunks(question, runbook, max_words, k). If empty,
    return ([], NOT_COVERED) WITHOUT calling the model. Otherwise make
    exactly one call: client.chat.completions.create(model="main",
    temperature=0, messages=[{"role": "system", "content": ANSWER_SYSTEM},
    {"role": "user", "content": <user text>}]) where <user text> is
        "Runbook excerpts:\\n" + one line per chunk "[<chunk_id>] <chunk_text>"
        (in the retrieved order, joined with "\\n") + "\\n\\nQuestion: " + question
    and return (chunk_ids, the reply's message content).
    """
    chunk_ids = retrieve_chunks(question, runbook, max_words, k)
    if not chunk_ids:
        return ([], NOT_COVERED)

    excerpts = []
    for chunk_id in chunk_ids:
        doc_id, chunk_number = chunk_id.split('#')
        for doc_id_r, text in runbook.items():
            if doc_id_r == doc_id:
                chunks = chunk_article(doc_id_r, text, max_words)
                for c_id, c_text in chunks:
                    if c_id == chunk_id:
                        excerpts.append(f"[{chunk_id}] {c_text}")
                        break

    user_text = "Runbook excerpts:\n" + "\n".join(excerpts) + "\n\nQuestion: " + question

    response = client.chat.completions.create(
        model="main",
        temperature=0,
        messages=[
            {"role": "system", "content": ANSWER_SYSTEM},
            {"role": "user", "content": user_text}
        ]
    )

    # Assuming the response object has a 'choices' attribute with a list of dictionaries
    # and each dictionary has a 'message' key with a 'content' key
    return (chunk_ids, response.choices[0].message.content)


if __name__ == "__main__":
    book = load_runbook()
    print(retrieve_chunks(QUESTION, book))
    print(answer_from_chunks(QUESTION, get_client(), book))
