"""ChromaDB service wrapper."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from ..utils import config as cfg
from ..utils.logger import get_logger

log = get_logger(__name__)


class ChromaService:
    def __init__(
        self,
        path: Optional[str] = None,
        collection_name: Optional[str] = None,
    ):
        import chromadb

        self.path = path or cfg.CHROMADB_PATH
        self.collection_name = collection_name or cfg.CHROMA_COLLECTION
        self.client = chromadb.PersistentClient(path=self.path)
        self._embedder = self._build_embedder()
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self._embedder,
        )

    def _build_embedder(self):
        """
        Preference order:
          1. OpenAI embeddings (if OPENAI_API_KEY set and provider openai)
          2. sentence-transformers (all-MiniLM-L6-v2) - fully local fallback
        """
        from chromadb.utils import embedding_functions

        if cfg.LLM_PROVIDER == "openai" and cfg.OPENAI_API_KEY:
            try:
                return embedding_functions.OpenAIEmbeddingFunction(
                    api_key=cfg.OPENAI_API_KEY,
                    model_name=cfg.EMBEDDING_MODEL,
                )
            except Exception as e:
                log.warning("OpenAI embeddings unavailable (%s); falling back to local", e)
        return embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )

    # ---------- write ----------

    def upsert_docs(self, docs: Iterable[Dict[str, Any]], batch_size: int = 500) -> int:
        docs = list(docs)
        total = 0
        for i in range(0, len(docs), batch_size):
            batch = docs[i : i + batch_size]
            ids = [d["doc_id"] for d in batch]
            texts = [d["text"] for d in batch]
            metas = [d.get("metadata", {}) for d in batch]
            self.collection.upsert(ids=ids, documents=texts, metadatas=metas)
            total += len(batch)
        return total

    # ---------- read ----------

    def query(self, query_text: str, n_results: int = 8, where: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        res = self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where,
        )
        out: List[Dict[str, Any]] = []
        if not res or "ids" not in res or not res["ids"]:
            return out
        ids = res["ids"][0]
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0] if res.get("distances") else [None] * len(ids)
        for i, _id in enumerate(ids):
            out.append(
                dict(
                    id=_id,
                    text=docs[i] if i < len(docs) else "",
                    metadata=metas[i] if i < len(metas) else {},
                    distance=dists[i] if i < len(dists) else None,
                )
            )
        return out

    def count(self) -> int:
        return int(self.collection.count())
