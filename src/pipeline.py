from .db import connect, init_db
from .retrieval import retrieve
from .llm import generate_answer
from .graph import related_entities, graph_data


class ClinicalQAPipeline:
    def __init__(self):
        init_db()

    def answer(self, question, provider="Extractive (no API)", api_key="", model="", audience="Clinician / medical student"):
        passages = retrieve(question, limit=10)
        with connect() as con:
            entities = related_entities(con, question)
        try:
            answer = generate_answer(question, passages, provider, api_key, model, audience)
        except Exception as exc:
            answer = f"Answer generation failed: {exc}"
        return {"answer": answer, "sources": passages, "entities": entities}

    def list_documents(self):
        with connect() as con:
            rows = con.execute("""SELECT d.name AS Document,COUNT(c.id) AS Chunks,
                d.added_at AS Added FROM documents d LEFT JOIN chunks c ON c.document_id=d.id
                GROUP BY d.id ORDER BY d.added_at DESC""").fetchall()
            return [dict(r) for r in rows]

    def graph_summary(self):
        with connect() as con:
            nodes = con.execute("SELECT COUNT(*) n FROM entities").fetchone()["n"]
            edges = con.execute("SELECT COUNT(*) n FROM relations").fetchone()["n"]
            chunks = con.execute("SELECT COUNT(*) n FROM chunks").fetchone()["n"]
            top = con.execute("""SELECT e.name AS Concept,e.entity_type AS Type,COUNT(r.id) AS Links
                FROM entities e LEFT JOIN relations r ON e.id=r.source_id OR e.id=r.target_id
                GROUP BY e.id ORDER BY Links DESC,e.name LIMIT 20""").fetchall()
            types = con.execute("SELECT entity_type,COUNT(*) AS total FROM entities GROUP BY entity_type ORDER BY total DESC").fetchall()
            relation_types = con.execute("SELECT relation,COUNT(*) AS total FROM relations GROUP BY relation ORDER BY total DESC").fetchall()
            return {"nodes": nodes, "edges": edges, "chunks": chunks,
                    "top": [dict(r) for r in top], "types": [dict(r) for r in types],
                    "relation_types": [dict(r) for r in relation_types]}

    def graph(self, focus=None, limit_nodes=100):
        return graph_data(limit_nodes=limit_nodes, focus=focus)
