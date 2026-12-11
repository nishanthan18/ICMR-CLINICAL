import re
from .db import connect
from .graph import extract_concepts


def _fts_query(query):
    terms = re.findall(r"[A-Za-z0-9]+", query)
    return " OR ".join('"' + t.replace('"', '""') + '"' for t in terms[:20])


def search(query, limit=8):
    match = _fts_query(query)
    if not match:
        return []
    with connect() as con:
        try:
            rows = con.execute("""SELECT c.id AS chunk_id,c.content,c.page,d.name,
                bm25(chunks_fts) AS rank FROM chunks_fts
                JOIN chunks c ON c.id=chunks_fts.rowid JOIN documents d ON d.id=c.document_id
                WHERE chunks_fts MATCH ? ORDER BY rank LIMIT ?""", (match, limit)).fetchall()
        except Exception:
            rows = []
        return [{"chunk_id": r["chunk_id"], "text": r["content"], "page": r["page"],
                 "document": r["name"], "score": float(-r["rank"]), "retrieval": "keyword"} for r in rows]


def graph_search(query, limit=8):
    concepts = extract_concepts(query)
    if not concepts:
        return []
    names = list(dict.fromkeys(x["name"] for x in concepts))
    with connect() as con:
        placeholders = ",".join("?" for _ in names)
        rows = con.execute(f"""SELECT DISTINCT c.id AS chunk_id,c.content,c.page,d.name,
            e.name AS matched_concept,r.relation FROM entities e
            JOIN relations r ON e.id=r.source_id OR e.id=r.target_id
            JOIN chunks c ON c.id=r.chunk_id JOIN documents d ON d.id=c.document_id
            WHERE e.name IN ({placeholders}) ORDER BY c.id DESC LIMIT ?""", names + [limit]).fetchall()
        return [{"chunk_id": r["chunk_id"], "text": r["content"], "page": r["page"],
                 "document": r["name"], "score": 0.0, "retrieval": "knowledge graph",
                 "matched_concept": r["matched_concept"], "relation": r["relation"]} for r in rows]


def retrieve(question, limit=8):
    """Combine text retrieval with evidence passages connected to graph concepts."""
    combined = {}
    for item in search(question, limit):
        combined[item["chunk_id"]] = item
    for item in graph_search(question, limit):
        if item["chunk_id"] not in combined:
            combined[item["chunk_id"]] = item
        else:
            combined[item["chunk_id"]]["retrieval"] = "keyword + knowledge graph"
    return list(combined.values())[:limit]
