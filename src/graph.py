"""Evidence-linked clinical concept graph built from uploaded guideline text.

Relations are extracted only when a local text pattern supports the direction.
Unclassified co-mentions are retained as 'co-mentioned-in-source-passage' and
must not be interpreted as clinical/causal relationships.
"""
import re
from collections import defaultdict

TERMS = {
    "hypertension": "condition", "high blood pressure": "condition", "blood pressure": "clinical_measure",
    "diabetes": "condition", "diabetes mellitus": "condition", "heart failure": "condition",
    "stroke": "condition", "asthma": "condition", "chronic kidney disease": "condition",
    "acute kidney injury": "condition", "dengue": "condition", "sepsis": "condition",
    "pneumonia": "condition", "tuberculosis": "condition", "malaria": "condition",
    "fever": "symptom", "chest pain": "symptom", "breathlessness": "symptom",
    "shortness of breath": "symptom", "headache": "symptom", "vomiting": "symptom",
    "cough": "symptom", "dehydration": "condition", "diarrhea": "symptom",
    "ecg": "investigation", "electrocardiogram": "investigation", "chest x-ray": "investigation",
    "serum creatinine": "investigation", "blood glucose": "investigation", "urine test": "investigation",
    "oxygen saturation": "clinical_measure", "complete blood count": "investigation",
    "antibiotic": "treatment", "antibiotics": "treatment", "insulin": "medication",
    "aspirin": "medication", "paracetamol": "medication", "salbutamol": "medication",
    "oxygen therapy": "treatment", "intravenous fluids": "treatment", "oral rehydration solution": "treatment",
    "referral": "workflow_action", "admission": "workflow_action", "monitoring": "workflow_action",
    "follow-up": "workflow_action", "investigation": "workflow_action", "treatment": "workflow_action",
}

RELATION_PATTERNS = [
    (r"\b(?:presents? with|presenting with|associated with|symptoms? include|characteri[sz]ed by)\b", "has_symptom"),
    (r"\b(?:investigate(?:d)? with|assess(?:ed)? using|measured using|perform|obtain)\b", "assessed_by"),
    (r"\b(?:treat(?:ed)? with|management includes|managed with|administer)\b", "treated_with"),
    (r"\b(?:refer(?:red)? to|referral to)\b", "referred_to"),
    (r"\b(?:monitor(?:ed|ing)? with|monitoring of)\b", "monitored_by"),
]


def _term_pattern(term):
    return re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", re.I)


def extract_concepts(text):
    found = []
    for term, entity_type in sorted(TERMS.items(), key=lambda x: len(x[0]), reverse=True):
        match = _term_pattern(term).search(text)
        if match:
            found.append({"name": term, "type": entity_type, "start": match.start(), "end": match.end()})
    # Avoid overlapping synonyms/long forms being counted as separate nodes.
    selected = []
    for item in sorted(found, key=lambda x: (x["start"], -(x["end"] - x["start"]))):
        if not any(item["start"] < old["end"] and item["end"] > old["start"] for old in selected):
            selected.append(item)
    return sorted(selected, key=lambda x: x["start"])


def _insert_relation(con, source_id, relation, target_id, chunk_id):
    if source_id != target_id:
        con.execute(
            "INSERT OR IGNORE INTO relations(source_id,relation,target_id,chunk_id) VALUES(?,?,?,?)",
            (source_id, relation, target_id, chunk_id),
        )


def update_graph(con, chunk_id, text):
    concepts = extract_concepts(text)
    if not concepts:
        return
    ids = {}
    for item in concepts:
        con.execute("INSERT OR IGNORE INTO entities(name,entity_type) VALUES(?,?)", (item["name"], item["type"]))
        row = con.execute("SELECT id FROM entities WHERE name=?", (item["name"],)).fetchone()
        ids[item["name"]] = row["id"]

    # Create a typed edge only when the sentence contains a recognised relation cue
    # between concepts. The edge retains the chunk ID as its evidence/provenance.
    sentences = re.split(r"(?<=[.!?;])\s+|\n+", text)
    for sentence in sentences:
        local = extract_concepts(sentence)
        if len(local) < 2:
            continue
        low = sentence.lower()
        relation = next((label for pattern, label in RELATION_PATTERNS if re.search(pattern, low)), None)
        if relation:
            _insert_relation(con, ids[local[0]["name"]], relation, ids[local[-1]["name"]], chunk_id)
        else:
            # This is explicitly a textual co-mention, not a medical assertion.
            for i, left in enumerate(local):
                for right in local[i + 1:]:
                    _insert_relation(con, ids[left["name"]], "co-mentioned-in-source-passage", ids[right["name"]], chunk_id)


def graph_data(limit_nodes=100, focus=None):
    from .db import connect
    with connect() as con:
        if focus:
            row = con.execute("SELECT id FROM entities WHERE name=? COLLATE NOCASE", (focus,)).fetchone()
            if row:
                rows = con.execute("""SELECT DISTINCT e.id,e.name,e.entity_type FROM entities e
                    WHERE e.id=? OR e.id IN (SELECT source_id FROM relations WHERE target_id=?
                    UNION SELECT target_id FROM relations WHERE source_id=?) LIMIT ?""",
                    (row["id"], row["id"], row["id"], limit_nodes)).fetchall()
            else:
                rows = []
        else:
            rows = con.execute("SELECT id,name,entity_type FROM entities ORDER BY name LIMIT ?", (limit_nodes,)).fetchall()
        ids = [r["id"] for r in rows]
        if not ids:
            return {"nodes": [], "edges": []}
        marks = ",".join("?" for _ in ids)
        edges = con.execute(f"""SELECT r.id,r.source_id,r.target_id,r.relation,r.chunk_id,
            s.name AS source,t.name AS target,d.name AS document,c.page,c.content
            FROM relations r JOIN entities s ON s.id=r.source_id JOIN entities t ON t.id=r.target_id
            JOIN chunks c ON c.id=r.chunk_id JOIN documents d ON d.id=c.document_id
            WHERE r.source_id IN ({marks}) AND r.target_id IN ({marks}) LIMIT 500""", ids + ids).fetchall()
        return {"nodes": [dict(r) for r in rows], "edges": [dict(r) for r in edges]}


def related_entities(con, query):
    concepts = extract_concepts(query)
    names = {x["name"] for x in concepts}
    if not names:
        return []
    ids = []
    for name in names:
        row = con.execute("SELECT id FROM entities WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        if row:
            ids.append(row["id"])
    related = set(names)
    for entity_id in ids:
        rows = con.execute("""SELECT e.name FROM relations r JOIN entities e ON e.id=r.target_id WHERE r.source_id=?
            UNION SELECT e.name FROM relations r JOIN entities e ON e.id=r.source_id WHERE r.target_id=?""",
            (entity_id, entity_id)).fetchall()
        related.update(r["name"] for r in rows)
    return sorted(related)
