import re
import pdfplumber
from .config import CHUNK_SIZE, CHUNK_OVERLAP
from .db import connect, init_db
from .graph import update_graph

def split_text(text):
    text = re.sub(r'\s+', ' ', text).strip()
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            boundary = text.rfind(". ", start, end)
            if boundary > start + CHUNK_SIZE // 2:
                end = boundary + 1
        part = text[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(text):
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
    return chunks

def save_chunks(name, path, page_texts):
    init_db()
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO documents(name,path) VALUES(?,?)", (name, str(path)))
        doc_id = con.execute("SELECT id FROM documents WHERE name=?", (name,)).fetchone()["id"]
        old_ids = [r["id"] for r in con.execute("SELECT id FROM chunks WHERE document_id=?", (doc_id,)).fetchall()]
        if old_ids:
            marks = ",".join("?" for _ in old_ids)
            con.execute(f"DELETE FROM relations WHERE chunk_id IN ({marks})", old_ids)
            con.execute(f"DELETE FROM chunks_fts WHERE rowid IN ({marks})", old_ids)
        con.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
        con.execute("DELETE FROM entities WHERE id NOT IN (SELECT source_id FROM relations UNION SELECT target_id FROM relations)")
        idx = 0
        for page, text in page_texts:
            for chunk in split_text(text):
                cur = con.execute("INSERT INTO chunks(document_id,chunk_index,page,content) VALUES(?,?,?,?)",
                                  (doc_id, idx, page, chunk))
                chunk_id = cur.lastrowid
                con.execute("INSERT INTO chunks_fts(rowid,content) VALUES(?,?)", (chunk_id, chunk))
                update_graph(con, chunk_id, chunk)
                idx += 1
        return idx

def ingest_pdf(path):
    page_texts = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ""
            if text.strip():
                page_texts.append((i, text))
    if not page_texts:
        raise ValueError("No selectable text found. OCR scanned PDFs before uploading.")
    return save_chunks(path.name, path, page_texts)

def ingest_text(name, text):
    return save_chunks(name, name, [(None, text)])
