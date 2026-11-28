import uuid
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.rag.store import PROJECT_ROOT, get_vector_store


KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge_base"


def prepare_documents(directory: Path):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=600,
        chunk_overlap=90,
    )

    documents = []
    ids = []

    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")

        original = Document(
            page_content=text,
            metadata={
                "source": f"knowledge_base/{path.name}",
                "title": path.stem,
            },
        )

        chunks = splitter.split_documents([original])

        for index, chunk in enumerate(chunks):
            chunk.metadata["chunk_index"] = index

            chunk_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{path.name}:{index}",
                )
            )

            documents.append(chunk)
            ids.append(chunk_id)

    return documents, ids


def main():
    documents, ids = prepare_documents(KNOWLEDGE_DIR)

    if not documents:
        raise RuntimeError("No knowledge documents found")

    print(f"Found {len(documents)} chunks")

    store = get_vector_store()
    store.add_documents(documents=documents, ids=ids)

    print(f"Stored {len(documents)} chunks in PostgreSQL")


if __name__ == "__main__":
    main()
