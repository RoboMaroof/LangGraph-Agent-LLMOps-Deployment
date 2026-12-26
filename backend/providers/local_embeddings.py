"""CPU embedding adapter. Only queries get the BGE retrieval instruction."""
import numpy as np

MODEL = "BAAI/bge-small-en-v1.5"
PREFIX = "Represent this sentence for searching relevant passages: "


class LocalEmbeddings:
    def __init__(self, *, offline=True, encoder=None):
        if encoder is None:
            from sentence_transformers import SentenceTransformer
            encoder = SentenceTransformer(MODEL, device="cpu", local_files_only=offline,
                                          trust_remote_code=False)
        self.encoder = encoder

    def encode(self, texts, *, queries=False):
        if not texts or any(not t.strip() for t in texts):
            raise ValueError("Expected nonempty inputs")
        inputs = [(PREFIX if queries else "") + t.strip() for t in texts]
        vectors = np.asarray(self.encoder.encode(
            inputs, normalize_embeddings=True, convert_to_numpy=True,
            show_progress_bar=False), dtype=np.float32)
        if vectors.shape != (len(inputs), 384) or not np.allclose(
                np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4):
            raise ValueError("Expected 384-dimensional unit vectors")
        return vectors
