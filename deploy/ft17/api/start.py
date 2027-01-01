"""Bootstrap an isolated local index once. Run a single API worker."""
from contextlib import closing
import os

from qdrant_client import QdrantClient

from ingestion.local_specs import load_specs
from ingestion.qdrant_pilot import STORE, collection_name, index
from providers.local_embeddings import LocalEmbeddings


def bootstrap():
    docs = load_specs()
    name = collection_name(docs)
    STORE.mkdir(parents=True, exist_ok=True)
    with closing(QdrantClient(path=str(STORE))) as client:
        if not client.collection_exists(name) or client.count(name, exact=True).count != len(docs):
            index(client, docs, LocalEmbeddings(offline=True))
            print("Indexed", name, flush=True)
        else:
            print("Reusing", name, flush=True)


if __name__ == "__main__":
    bootstrap()
    os.execlp("python", "python", "-m", "uvicorn", "engineering.api:app",
              "--host", "127.0.0.1", "--port", "8000", "--workers", "1")
