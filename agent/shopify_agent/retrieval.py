"""Retrieval over the business knowledge base, stored in a Chroma vector database.

The knowledge base (agent/knowledge/*.txt) holds metric definitions, segment
rules, table docs and data-quality notes. Each "## " section becomes one chunk,
embedded and stored in Chroma; search_docs returns the closest chunks so the
agent can ground definitions ("what counts as revenue?") instead of guessing.

Embeddings come from Ollama (nomic-embed-text) by default. HashingEmbedder is a
dependency-free fallback used in unit tests.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from pathlib import Path

import chromadb
import httpx

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
COLLECTION = "shopify_knowledge"


class OllamaEmbedder:
    def __init__(self, model: str | None = None, host: str | None = None):
        self.model = model or os.environ.get("EMBED_MODEL", "nomic-embed-text")
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host

    def __call__(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        # nomic-embed-text expects task prefixes for documents and queries.
        prefix = "search_query: " if kind == "query" else "search_document: "
        r = httpx.post(f"{self.host}/api/embed",
                       json={"model": self.model, "input": [prefix + t for t in texts]},
                       timeout=120)
        r.raise_for_status()
        return r.json()["embeddings"]


class HashingEmbedder:
    """Bag-of-words hashed into a fixed vector. Deterministic, no model needed."""

    def __init__(self, dim: int = 512):
        self.dim = dim

    def __call__(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for w in re.findall(r"[a-z0-9_]+", t.lower()):
                h = int(hashlib.md5(w.encode()).hexdigest(), 16)
                v[h % self.dim] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


def load_chunks(knowledge_dir: Path = KNOWLEDGE_DIR) -> list[dict]:
    chunks = []
    for path in sorted(knowledge_dir.glob("*.txt")):
        text = path.read_text()
        title = text.splitlines()[0].lstrip("# ").strip()
        for section in re.split(r"\n(?=## )", text):
            lines = section.strip().splitlines()
            if not lines or lines[0].startswith("# "):
                lines = lines[1:]  # drop the file title line
            body = "\n".join(lines).strip()
            if not body:
                continue
            heading = lines[0].lstrip("# ").strip() if lines[0].startswith("## ") else title
            chunks.append({"id": f"{path.stem}:{heading}", "source": path.name,
                           "heading": heading, "text": f"{title} / {heading}\n{body}"})
    return chunks


class KnowledgeBase:
    def __init__(self, embedder=None, persist_dir: str | None = None):
        self.embedder = embedder or OllamaEmbedder()
        persist_dir = persist_dir or os.environ.get("CHROMA_DIR")
        self.client = (chromadb.PersistentClient(path=persist_dir) if persist_dir
                       else chromadb.EphemeralClient())
        # One collection per embedder, so vectors of different sizes never mix.
        name = f"{COLLECTION}_{type(self.embedder).__name__.lower()}"
        self.col = self.client.get_or_create_collection(
            name, embedding_function=None, metadata={"hnsw:space": "cosine"})
        if self.col.count() == 0:
            self.index()

    def index(self) -> int:
        chunks = load_chunks()
        self.col.add(ids=[c["id"] for c in chunks],
                     documents=[c["text"] for c in chunks],
                     metadatas=[{"source": c["source"], "heading": c["heading"]} for c in chunks],
                     embeddings=self.embedder([c["text"] for c in chunks], kind="document"))
        return len(chunks)

    def search(self, query: str, k: int = 3) -> list[dict]:
        res = self.col.query(query_embeddings=self.embedder([query], kind="query"), n_results=k)
        return [{"source": m["source"], "heading": m["heading"], "text": d,
                 "score": round(1 - dist, 3)}
                for d, m, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])]
