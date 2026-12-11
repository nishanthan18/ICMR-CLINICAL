# ICMR Clinical Knowledge Graph Q&A

Python + Streamlit prototype for evidence-grounded question answering over user-uploaded ICMR Standard Treatment Workflow (STW) and clinical guideline PDFs.

## Features
- PDF text extraction with page references and overlapping passage chunking.
- SQLite FTS5 full-text search.
- Clinical concept nodes with categories such as condition, symptom, medication, treatment, investigation and workflow action.
- Text-pattern-based typed relationships (for example, `has_symptom`, `assessed_by`, `treated_with`, `referred_to`) when a relation cue is present in a source passage.
- Explicitly labelled co-mention links when no supported relation cue is detected.
- Interactive Plotly graph with concept focus, relationship table and source passage evidence.
- Combined text + graph evidence retrieval for Q&A.
- Extractive mode without an API, or optional Groq/Gemini answer generation.

## Important clinical limitations
This is a research/education information retrieval prototype, not a medical device, diagnostic system, or substitute for a qualified clinician. Do not use it to make patient-specific treatment decisions. All extracted relations are heuristic text-pattern results and require clinical validation. A co-mention edge means only that two concepts occur in the same source passage; it does not establish causation, treatment, or recommendation. No clinical PDFs are bundled. Do not upload identifiable patient records.

## Setup (Windows PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Add ICMR documents
1. Obtain current guideline/STW PDFs from the official ICMR website: https://www.icmr.gov.in/standard-treatment-workflows-stws
2. Open the Knowledge base tab and upload searchable PDFs.
3. Click Process uploaded PDFs.
4. Explore the Knowledge graph tab or ask questions in the Q&A tab.

Scanned/image-only PDFs need OCR before upload; this prototype extracts selectable PDF text only.

## API configuration
Choose Extractive (no API) to run without a model key. For Groq or Gemini, select the provider in the sidebar, enter your key, and use a model available to your account. The Groq default is `openai/gpt-oss-120b`; Gemini default is `gemini-2.0-flash`. Never commit API keys.

## Architecture
1. `src/ingest.py`: extracts PDF text, chunks it, stores passages and calls graph extraction.
2. `src/graph.py`: extracts vocabulary concepts and evidence-linked typed or co-mention relationships.
3. `src/retrieval.py`: combines SQLite FTS5 retrieval with graph-connected passage retrieval.
4. `src/pipeline.py`: coordinates retrieval, answer generation, document listing and graph queries.
5. `app.py`: Streamlit UI, graph visualization and source evidence exploration.

The graph is a transparent heuristic prototype, not a validated SNOMED CT/UMLS ontology. Concept coverage is limited by the vocabulary in `src/graph.py`; extend it carefully and validate the resulting graph with qualified clinical reviewers.
