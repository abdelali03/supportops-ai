from app.rag.store import get_vector_store


def search_policy_chunks(question: str, k: int = 3) -> list[dict]:
    if not question.strip():
        raise ValueError("Question must not be empty")

    if not 1 <= k <= 10:
        raise ValueError("k must be between 1 and 10")

    store = get_vector_store()

    documents = store.similarity_search(
        query=question,
        k=k,
    )

    return [
        {
            "source": doc.metadata.get("source", "unknown"),
            "chunk_index": doc.metadata.get("chunk_index", -1),
            "text": doc.page_content,
        }
        for doc in documents
    ]
