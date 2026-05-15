from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma

from app.core.config import get_settings

from functools import lru_cache

from langchain_huggingface import HuggingFaceEmbeddings

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_embedding_model() -> HuggingFaceEmbeddings:
    settings = get_settings()
    return HuggingFaceEmbeddings(model_name=settings.embedding_model_name)


def get_vector_store() -> Chroma:
    settings = get_settings()
    embedding = get_embedding_model()

    return Chroma(
        collection_name=settings.chroma_collection_name,
        embedding_function=embedding,
        persist_directory=settings.chroma_persist_dir,
        client_settings=ChromaSettings(anonymized_telemetry=False),
    )
