"""One local Qdrant client per application process. Reuse the pilot index."""
from ingestion.local_specs import load_specs
from ingestion.qdrant_pilot import STORE, collection_name
from providers.local_embeddings import LocalEmbeddings


class LocalStore:
    def __init__(self):
        from qdrant_client import QdrantClient
        docs = load_specs()
        self.name = collection_name(docs)
        if not STORE.is_dir():
            raise RuntimeError("Run python -m ingestion.qdrant_pilot first.")
        self.encoder = LocalEmbeddings(offline=True)
        self.db = QdrantClient(path=str(STORE))
        try:
            if not self.db.collection_exists(self.name) or self.db.count(
                    collection_name=self.name, exact=True).count != len(docs):
                raise RuntimeError("FT17 index missing or incomplete. Rebuild with ingestion.qdrant_pilot.")
        except Exception:
            self.close()
            raise

    def embed(self, question):
        return self.encoder.encode([question], queries=True)[0].tolist()

    def find(self, vector, variant, period):
        from qdrant_client import models as m
        terms = {"product": "FT17", "variant": variant,
                 "status" if period == "current" else "revision": period}
        filters = m.Filter(must=[m.FieldCondition(key=k, match=m.MatchValue(value=v))
                                 for k, v in terms.items()])
        hits = self.db.query_points(collection_name=self.name, query=vector, query_filter=filters,
                                    limit=2, with_payload=True).points
        return [dict(hit.payload, score=float(hit.score)) for hit in hits]

    def close(self):
        self.db.close()
