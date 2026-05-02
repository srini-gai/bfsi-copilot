"""
kg_rag.py v3 — FAISS (OpenAI embeddings) + optional Neo4j Graph-RAG for BFSI Copilot.

CLI:
  python kg_rag.py ingest <path/to/doc.pdf>
  python kg_rag.py search <query>
  python kg_rag.py ask <question>

Imported by mcp_servers/tools.py:
  from kg_rag import retrieve, answer, get_driver, ensure_schema,
                     ingest_document, read_document
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import pickle
import sys
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from dotenv import load_dotenv

# Load .env before any API calls — pydantic-settings does not write to os.environ
_env_path = Path(__file__).parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)
else:
    load_dotenv(Path(__file__).parent / ".env")

log = logging.getLogger("bfsi.kg_rag")

# ── Paths ──────────────────────────────────────────────────────────
_BASE = Path(__file__).parent


def _resolve_index_dir() -> Path:
    # pydantic-settings loads .env into the settings object but does NOT
    # write values back to os.environ, so os.getenv() alone misses them.
    # Check settings first, then env, then fall back to .kg_index.
    try:
        from config import settings
        return Path(settings.kg_index_dir)
    except Exception:
        return Path(os.getenv("KG_INDEX_DIR", str(_BASE / ".kg_index")))


_INDEX_DIR = _resolve_index_dir()
_INDEX_PATH = _INDEX_DIR / "index.faiss"
_META_PATH = _INDEX_DIR / "meta.pkl"

EMBED_DIM = 1536  # OpenAI text-embedding-3-small


# ── Return-type dataclasses ────────────────────────────────────────

@dataclasses.dataclass
class Chunk:
    chunk_id: str
    body: str
    source: str
    score: float


@dataclasses.dataclass
class Entity:
    name: str
    type: str = "CONCEPT"


@dataclasses.dataclass
class GraphResult:
    entities: list[Entity] = dataclasses.field(default_factory=list)
    relations: list[dict] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class RetrieveResult:
    chunks: list[Chunk] = dataclasses.field(default_factory=list)
    graph: GraphResult = dataclasses.field(default_factory=GraphResult)


@dataclasses.dataclass
class IngestStats:
    chunks: int = 0
    entities_created: int = 0
    entities_merged: int = 0
    relations: int = 0


# ── Config helpers ─────────────────────────────────────────────────

def _get_settings():
    try:
        from config import settings
        return settings
    except Exception:
        return None


def _openai_key() -> str:
    s = _get_settings()
    return (s.openai_api_key if s else None) or os.getenv("OPENAI_API_KEY", "")


def _anthropic_key() -> str:
    s = _get_settings()
    return (s.anthropic_api_key if s else None) or os.getenv("ANTHROPIC_API_KEY", "")


def _neo4j_config() -> tuple[str, str, str]:
    s = _get_settings()
    if s:
        return s.neo4j_uri, s.neo4j_username, s.neo4j_password
    return (
        os.getenv("NEO4J_URI", ""),
        os.getenv("NEO4J_USERNAME", "neo4j"),
        os.getenv("NEO4J_PASSWORD", ""),
    )


# ── Embedding ──────────────────────────────────────────────────────

def embed_documents(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.zeros((0, EMBED_DIM), dtype="float32")
    from openai import OpenAI
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
    all_vecs = []
    batch_size = 20
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=batch,
        )
        vecs = np.array([d.embedding for d in response.data], dtype="float32")
        faiss.normalize_L2(vecs)
        all_vecs.append(vecs)
    return np.vstack(all_vecs)


def embed_query(text: str) -> np.ndarray:
    from openai import OpenAI
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=[text],
    )
    vec = np.array([response.data[0].embedding], dtype="float32")
    faiss.normalize_L2(vec)
    return vec


# ── FAISS VectorStore ──────────────────────────────────────────────

class VectorStore:
    def __init__(self, dim: int | None = None) -> None:
        self._dim: int | None = dim
        self._index: faiss.IndexFlatIP | None = None
        self._meta: list[dict] = []

    def _ensure_index(self, dim: int) -> None:
        if self._index is None:
            self._dim = dim
            self._index = faiss.IndexFlatIP(dim)

    def add(self, chunks: list[dict]) -> None:
        texts = [c["text"] for c in chunks]
        vecs = embed_documents(texts)
        self._ensure_index(vecs.shape[1])
        if vecs.shape[1] != self._dim:
            log.warning("Dim mismatch: index=%d vs new=%d — skipping batch", self._dim, vecs.shape[1])
            return
        self._index.add(vecs)
        self._meta.extend(chunks)

    def search(self, query: str, k: int = 5) -> list[dict]:
        if self._index is None or self._index.ntotal == 0:
            return []
        qvec = embed_query(query)
        if qvec.shape[1] != self._dim:
            log.warning("Query dim %d != index dim %d — returning empty", qvec.shape[1], self._dim)
            return []
        k = min(k, self._index.ntotal)
        scores, ids = self._index.search(qvec, k)
        results = []
        for score, idx in zip(scores[0], ids[0]):
            if idx < 0:
                continue
            meta = self._meta[idx]
            results.append({
                "chunk_id": meta.get("chunk_id", f"chunk-{idx}"),
                "text": meta.get("text", ""),
                "source": meta.get("source", "unknown"),
                "page": meta.get("page", 0),
                "score": float(score),
            })
        return results

    @property
    def total(self) -> int:
        return self._index.ntotal if self._index else 0

    def save(self) -> None:
        _INDEX_DIR.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(_INDEX_PATH))
        with open(_META_PATH, "wb") as f:
            pickle.dump({"meta": self._meta, "dim": self._dim}, f)
        log.info("Saved %d vectors (dim=%d) to %s", self.total, self._dim, _INDEX_PATH)

    @classmethod
    def load(cls) -> "VectorStore":
        store = cls()
        if _INDEX_PATH.exists() and _META_PATH.exists():
            store._index = faiss.read_index(str(_INDEX_PATH))
            with open(_META_PATH, "rb") as f:
                data = pickle.load(f)
            # Handle old format (bare list) and new format (dict with meta + dim)
            if isinstance(data, list):
                store._meta = data
                store._dim = store._index.d
            else:
                store._meta = data.get("meta", [])
                store._dim = data.get("dim", store._index.d)
            log.info("Loaded %d vectors (dim=%d) from %s", store.total, store._dim, _INDEX_PATH)
        else:
            log.warning("No FAISS index at %s — starting empty", _INDEX_PATH)
        return store


# ── Singleton ──────────────────────────────────────────────────────

_store: VectorStore | None = None


def get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore.load()
    return _store


def save_store() -> None:
    get_store().save()


def search_chunks(query: str, k: int = 5) -> list[dict]:
    return get_store().search(query, k)


# ── Neo4j ──────────────────────────────────────────────────────────

_driver = None


def get_driver():
    global _driver
    if _driver is not None:
        return _driver
    uri, user, pw = _neo4j_config()
    if not uri:
        return None
    try:
        from neo4j import GraphDatabase
        _driver = GraphDatabase.driver(uri, auth=(user, pw))
        _driver.verify_connectivity()
        log.info("Neo4j connected: %s", uri)
    except Exception as e:
        log.warning("Neo4j unavailable: %s", e)
        _driver = None
    return _driver


def ensure_schema() -> None:
    driver = get_driver()
    if not driver:
        log.info("Neo4j not configured — skipping schema setup")
        return
    try:
        with driver.session() as s:
            s.run(
                "CREATE CONSTRAINT entity_name IF NOT EXISTS "
                "FOR (e:Entity) REQUIRE e.name IS UNIQUE"
            )
        log.info("Neo4j schema ready")
    except Exception as e:
        log.warning("Schema setup failed: %s", e)


def _upsert_entities(
    entities: list[dict], relations: list[dict], source: str
) -> tuple[int, int, int]:
    driver = get_driver()
    if not driver:
        return 0, 0, 0
    created = merged = rels = 0
    try:
        with driver.session() as s:
            for e in entities:
                rec = s.run(
                    """
                    MERGE (n:Entity {name: $name})
                    ON CREATE SET n.type=$type, n.mention_count=1, n.sources=[$source]
                    ON MATCH  SET n.mention_count = n.mention_count + 1
                    RETURN (n.mention_count = 1) AS was_created
                    """,
                    name=e["name"], type=e.get("type", "CONCEPT"), source=source,
                ).single()
                if rec and rec["was_created"]:
                    created += 1
                else:
                    merged += 1
            for r in relations:
                rel_type = r.get("relation", "RELATES_TO").upper().replace(" ", "_")
                s.run(
                    f"MATCH (a:Entity {{name: $from_n}}), (b:Entity {{name: $to_n}}) "
                    f"MERGE (a)-[:{rel_type}]->(b)",
                    from_n=r["from"], to_n=r["to"],
                )
                rels += 1
    except Exception as e:
        log.warning("Entity upsert failed: %s", e)
    return created, merged, rels


# ── Entity extraction (Haiku) ──────────────────────────────────────

def extract_entities_relations(text: str) -> dict:
    try:
        return _extract_entities_relations_inner(text)
    except Exception as e:
        log.warning("Entity extraction failed: %s", e)
        return {"entities": [], "relations": []}


def _extract_entities_relations_inner(text: str) -> dict:
    key = _anthropic_key()
    if not key:
        return {"entities": [], "relations": []}
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key)
        resp = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            tools=[{
                "name": "extract_kg",
                "description": "Extract insurance domain entities and relations.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "entities": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "type": {
                                        "type": "string",
                                        "enum": ["CONDITION", "CLAUSE", "ICD_CODE",
                                                 "POLICY", "COVERAGE", "EXCLUSION", "CONCEPT"],
                                    },
                                },
                                "required": ["name", "type"],
                            },
                        },
                        "relations": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "from": {"type": "string"},
                                    "relation": {"type": "string"},
                                    "to": {"type": "string"},
                                },
                                "required": ["from", "relation", "to"],
                            },
                        },
                    },
                    "required": ["entities", "relations"],
                },
            }],
            tool_choice={"type": "tool", "name": "extract_kg"},
            messages=[{
                "role": "user",
                "content": (
                    f"Extract BFSI entities and relations from this policy text:\n\n"
                    f"{text[:2000]}"
                ),
            }],
        )
        tool = next((b for b in resp.content if b.type == "tool_use"), None)
        if tool:
            return tool.input
    except Exception:
        raise
    return {"entities": [], "relations": []}


# ── Text utilities ─────────────────────────────────────────────────

def chunk_text(
    text: str, source: str, size: int = 400, overlap: int = 80
) -> list[dict]:
    words = text.split()
    chunks: list[dict] = []
    start = 0
    idx = 0
    while start < len(words):
        end = min(start + size, len(words))
        body = " ".join(words[start:end])
        if body.strip():
            chunks.append({
                "chunk_id": f"{source}::{idx}",
                "text": body,
                "source": source,
                "page": 0,
            })
            idx += 1
        start += size - overlap
    return chunks


def read_document(path: str) -> str:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(p))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return p.read_text(encoding="utf-8", errors="replace")


# ── Ingest pipeline ────────────────────────────────────────────────

def ingest_document(text: str, source: str) -> IngestStats:
    store = get_store()
    chunks = chunk_text(text, source)
    if not chunks:
        log.warning("No chunks produced for %s", source)
        return IngestStats()

    store.add(chunks)
    store.save()

    sample = " ".join(text.split()[:4000])
    kg_data = extract_entities_relations(sample)
    created, merged, rels = _upsert_entities(
        kg_data.get("entities", []),
        kg_data.get("relations", []),
        source,
    )

    log.info(
        "Ingested %d chunks, %d entities (%d new, %d merged), %d relations from %s",
        len(chunks), created + merged, created, merged, rels, source,
    )
    return IngestStats(
        chunks=len(chunks),
        entities_created=created,
        entities_merged=merged,
        relations=rels,
    )


# ── Retrieve (FAISS + Neo4j graph expansion) ───────────────────────

def _expand_graph(query_terms: list[str], hops: int) -> GraphResult:
    driver = get_driver()
    if not driver or hops == 0:
        return GraphResult()
    entities: list[Entity] = []
    relations: list[dict] = []
    try:
        with driver.session() as s:
            for term in query_terms[:5]:
                recs = s.run(
                    """
                    MATCH (e:Entity)
                    WHERE toLower(e.name) CONTAINS toLower($term)
                    OPTIONAL MATCH (e)-[r]-(n:Entity)
                    WITH e, collect(DISTINCT {relation: type(r), other: n.name})[..5] AS nbrs
                    RETURN e.name AS name, e.type AS type, nbrs
                    LIMIT 10
                    """,
                    term=term,
                ).data()
                for rec in recs:
                    entities.append(Entity(name=rec["name"], type=rec.get("type", "CONCEPT")))
                    for nbr in rec.get("nbrs", []):
                        if nbr.get("other"):
                            relations.append({
                                "from": rec["name"],
                                "relation": nbr["relation"],
                                "to": nbr["other"],
                            })
    except Exception as e:
        log.warning("Graph expansion failed: %s", e)
    return GraphResult(entities=entities, relations=relations)


def retrieve(question: str, top_k: int = 5, hops: int = 1) -> RetrieveResult:
    raw = get_store().search(question, k=top_k)
    chunks = [
        Chunk(
            chunk_id=r.get("chunk_id", f"chunk-{i}"),
            body=r["text"],
            source=r["source"],
            score=r["score"],
        )
        for i, r in enumerate(raw)
    ]
    query_terms = [w for w in question.lower().split() if len(w) > 4][:6]
    graph = _expand_graph(query_terms, hops)
    return RetrieveResult(chunks=chunks, graph=graph)


# ── Answer (retrieve + Claude Sonnet) ─────────────────────────────

def answer(question: str, top_k: int = 5, hops: int = 1) -> tuple[str, RetrieveResult]:
    result = retrieve(question, top_k=top_k, hops=hops)
    if not result.chunks:
        return "No relevant policy documents found. Ingest documents first.", result

    context_parts: list[str] = []
    for i, c in enumerate(result.chunks, 1):
        context_parts.append(f"[{i}] ({c.source})\n{c.body}")
    if result.graph.entities:
        names = ", ".join(e.name for e in result.graph.entities[:10])
        context_parts.append(f"\nRelated concepts: {names}")
    context = "\n\n".join(context_parts)

    key = _anthropic_key()
    if not key:
        return f"ANTHROPIC_API_KEY not set. Top result: {result.chunks[0].body[:200]}", result

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key)
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": (
                    "Answer this insurance question using only the provided policy excerpts. "
                    "Cite sources as [1], [2] etc.\n\n"
                    f"Question: {question}\n\n"
                    f"Policy excerpts:\n{context}"
                ),
            }],
        )
        text = resp.content[0].text if resp.content else ""
        return text, result
    except Exception as e:
        log.warning("Answer generation failed: %s", e)
        return f"Error: {e}. Top chunk: {result.chunks[0].body[:200]}", result


# ── Legacy backward-compat wrapper ─────────────────────────────────

def ingest_pdf(pdf_path: str) -> int:
    text = read_document(pdf_path)
    source = Path(pdf_path).name
    stats = ingest_document(text, source)
    return stats.chunks


# ── CLI ────────────────────────────────────────────────────────────

def _cli() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python kg_rag.py ingest <path/to/doc.pdf>")
        print("  python kg_rag.py search <query>")
        print("  python kg_rag.py ask <question>")
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "ingest":
        if len(sys.argv) < 3:
            print("Error: provide a PDF or folder path")
            sys.exit(1)
        path = Path(sys.argv[2])
        if path.is_dir():
            pdfs = list(path.glob("*.pdf")) + list(path.glob("*.txt"))
            for p in pdfs:
                text = read_document(str(p))
                stats = ingest_document(text, p.name)
                print(f"[DONE] {p.name}: {stats.chunks} chunks, "
                      f"{stats.entities_created} new entities, {stats.relations} relations")
        else:
            n = ingest_pdf(str(path))
            print(f"[DONE] Ingested {n} chunks from {path}")

    elif cmd == "search":
        query = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "coverage"
        results = search_chunks(query, k=5)
        if not results:
            print("[EMPTY] No results — run ingest first.")
            sys.exit(0)
        for i, r in enumerate(results, 1):
            print(f"\n[{i}] {r['source']}  score={r['score']:.3f}")
            print(f"    {r['text'][:200]}")

    elif cmd == "ask":
        question = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else "What is covered?"
        text, result = answer(question)
        print(f"\n[ANSWER]\n{text}")
        print(f"\n[SOURCES] {sorted({c.source for c in result.chunks})}")

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    _cli()
