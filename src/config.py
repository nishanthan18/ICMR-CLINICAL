from pathlib import Path
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "documents"
PROCESSED_DIR = DATA_DIR / "processed"
DB_PATH = DATA_DIR / "clinical_knowledge.db"
for path in (DATA_DIR, DOCS_DIR, PROCESSED_DIR):
    path.mkdir(parents=True, exist_ok=True)
CHUNK_SIZE = 1100
CHUNK_OVERLAP = 180
TOP_K = 6
