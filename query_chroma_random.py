from __future__ import annotations

import random
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    persist_dir = Path(settings.chroma_persist_dir).resolve()
    collection_name = settings.chroma_collection_name

    client = chromadb.PersistentClient(
        path=str(persist_dir),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    collection = client.get_collection(name=collection_name)

    all_rows = collection.get(include=[])
    all_ids = all_rows.get("ids", [])
    total = len(all_ids)
    if total == 0:
        print("chroma collection is empty")
        return

    sample_size = min(5, total)
    sampled_ids = random.sample(all_ids, sample_size)

    sampled_rows = collection.get(ids=sampled_ids, include=["metadatas", "documents"])
    ids = sampled_rows.get("ids", [])
    documents = sampled_rows.get("documents", [])
    metadatas = sampled_rows.get("metadatas", [])

    print(f"collection={collection_name} persist_dir={persist_dir}")
    print(f"total_docs={total} sampled={sample_size}")
    for idx, row_id in enumerate(ids, start=1):
        document = documents[idx - 1] if idx - 1 < len(documents) else None
        metadata = metadatas[idx - 1] if idx - 1 < len(metadatas) else None
        print(f"\n[{idx}] id={row_id}")
        print(f"document={document}")
        print(f"metadata={metadata}")


if __name__ == "__main__":
    main()
