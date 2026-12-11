?:::
```python
import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import networkx as nx

from src.pipeline import ClinicalQAPipeline
from src.ingest import ingest_pdf
from src.config import DOCS_DIR

# Load .env variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

def get_config(key, default=""):
    """Get configuration from Streamlit Secrets or environment."""
    try:
        value = st.secrets.get(key)
        if value:
            return str(value)
    except Exception:
        pass

    return os.getenv(key, default)


GROQ_API_KEY = get_config("GROQ_API_KEY")
GEMINI_API_KEY = get_config("GEMINI_API_KEY")

GROQ_MODEL = get_config(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

GEMINI_MODEL = get_config(
    "GEMINI_MODEL",
    "gemini-2.0-flash"
)


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="ICMR Clinical Knowledge Graph Q&A",
    page_icon="🩺",
    layout="wide"
)

st.title("🩺 ICMR Clinical Knowledge Graph Q&A")

st.caption(
    "Evidence-grounded clinical question answering using "
    "uploaded ICMR Standard Treatment Workflows and guidelines."
)

st.markdown("""
<style>
.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
}

[data-testid='stMetric'] {
    background: rgba(120,120,140,.08);
    padding: 14px;
    border-radius: 12px;
}

.graph-note {
    font-size: .88rem;
    opacity: .8;
}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# SIDEBAR CONFIGURATION
# --------------------------------------------------

with st.sidebar:

    st.header("⚙️ Configuration")

    provider = st.selectbox(
        "Answer generation",
        [
            "Extractive (no API)",
            "Groq",
            "Gemini"
        ]
    )

    api_key = ""
    model = ""

    if provider == "Groq":

        api_key = GROQ_API_KEY
        model = GROQ_MODEL

        if api_key:
            st.success("Groq API configured")
        else:
            st.error("Groq API key not configured")

    elif provider == "Gemini":

        api_key = GEMINI_API_KEY
        model = GEMINI_MODEL

        if api_key:
            st.success("Gemini API configured")
        else:
            st.error("Gemini API key not configured")

    else:
        st.success("No API required")

    st.divider()

    st.markdown("**Official source**")

    st.markdown(
        "[ICMR Standard Treatment Workflows]"
        "(https://www.icmr.gov.in/standard-treatment-workflows-stws)"
    )

    st.info(
        "Upload official guideline PDFs you are authorized to use. "
        "Do not upload identifiable patient records."
    )


# --------------------------------------------------
# INITIALIZE PIPELINE
# --------------------------------------------------

pipe = ClinicalQAPipeline()

tab_qa, tab_docs, tab_graph = st.tabs([
    "💬 Ask a clinical question",
    "📚 Knowledge base",
    "🕸️ Knowledge graph"
])


# --------------------------------------------------
# KNOWLEDGE BASE
# --------------------------------------------------

with tab_docs:

    st.subheader("Build the clinical knowledge base")

    uploads = st.file_uploader(
        "Upload ICMR STW / clinical guideline PDFs",
        type=["pdf"],
        accept_multiple_files=True
    )

    if st.button(
        "Process uploaded PDFs",
        type="primary",
        disabled=not uploads
    ):

        progress = st.progress(0)

        for i, uploaded in enumerate(uploads):

            dest = DOCS_DIR / uploaded.name

            dest.write_bytes(uploaded.getvalue())

            try:

                count = ingest_pdf(dest)

                st.success(
                    f"{uploaded.name}: indexed {count} text passages "
                    "and updated graph evidence."
                )

            except Exception as exc:

                st.error(f"{uploaded.name}: {exc}")

            progress.progress((i + 1) / len(uploads))

        st.rerun()

    docs = pipe.list_documents()

    if docs:

        st.write(f"**Indexed documents: {len(docs)}**")

        st.dataframe(
            pd.DataFrame(docs),
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info(
            "No documents indexed. Upload searchable ICMR PDFs "
            "to start building the graph."
        )


# --------------------------------------------------
# CLINICAL QUESTION ANSWERING
# --------------------------------------------------

with tab_qa:

    st.subheader("Ask questions using text and graph evidence")

    question = st.text_area(
        "Clinical question",
        placeholder=(
            "Example: According to the uploaded guideline, "
            "how is hypertension assessed and what investigations are mentioned?"
        ),
        height=110
    )

    audience = st.selectbox(
        "Response style",
        [
            "Clinician / medical student",
            "General explanation"
        ]
    )

    missing_api = (
        (provider == "Groq" and not GROQ_API_KEY)
        or
        (provider == "Gemini" and not GEMINI_API_KEY)
    )

    if st.button(
        "Retrieve evidence and answer",
        type="primary",
        disabled=not question.strip() or missing_api
    ):

        with st.spinner(
            "Searching guideline passages and connected graph concepts..."
        ):

            try:

                result = pipe.answer(
                    question,
                    provider,
                    api_key,
                    model,
                    audience
                )

                st.markdown("### Answer")

                st.markdown(result["answer"])

                if result["entities"]:

                    st.markdown(
                        "**Graph concepts identified:** "
                        + " · ".join(result["entities"])
                    )

                st.markdown("### Source evidence")

                if result["sources"]:

                    for item in result["sources"]:

                        label = (
                            f"{item['document']} | "
                            f"Page {item.get('page') or 'N/A'} | "
                            f"{item.get('retrieval', 'text search')}"
                        )

                        with st.expander(label):

                            st.write(item["text"])

                            st.caption(
                                f"Passage ID: {item['chunk_id']} | "
                                f"Retrieval: {item.get('retrieval', 'keyword')}"
                            )

                else:

                    st.warning(
                        "No matching evidence was found. Upload the "
                        "relevant ICMR guideline or try the terminology "
                        "used in the document."
                    )

                st.caption(
                    "Research and educational support only. "
                    "This system does not diagnose or prescribe. "
                    "Verify all information against the cited original "
                    "guideline and consult a qualified clinician."
                )

            except Exception as exc:

                st.error(f"Unable to generate answer: {exc}")


# --------------------------------------------------
# KNOWLEDGE GRAPH
# --------------------------------------------------

with tab_graph:

    st.subheader("Interactive clinical knowledge graph")

    summary = pipe.graph_summary()

    c1, c2, c3 = st.columns(3)

    c1.metric("Concept nodes", summary["nodes"])

    c2.metric("Evidence relationships", summary["edges"])

    c3.metric("Indexed passages", summary["chunks"])

    if summary["nodes"]:

        concepts = pipe.graph(limit_nodes=500)["nodes"]

        concept_names = sorted(
            x["name"] for x in concepts
        )

        focus = st.selectbox(
            "Explore a clinical concept",
            ["All concepts"] + concept_names
        )

        graph = pipe.graph(
            focus=None if focus == "All concepts" else focus,
            limit_nodes=100
        )

        nodes = graph["nodes"]
        edges = graph["edges"]

        if nodes:

            G = nx.Graph()

            for node in nodes:

                G.add_node(
                    node["id"],
                    label=node["name"],
                    kind=node["entity_type"]
                )

            for edge in edges:

                G.add_edge(
                    edge["source_id"],
                    edge["target_id"],
                    relation=edge["relation"]
                )

            if len(G.nodes) > 1:

                positions = nx.spring_layout(
                    G,
                    seed=17,
                    k=0.9,
                    iterations=80
                )

            else:

                positions = {
                    next(iter(G.nodes)): (0, 0)
                }

            edge_x = []
            edge_y = []

            for a, b in G.edges:

                x0, y0 = positions[a]
                x1, y1 = positions[b]

                edge_x += [x0, x1, None]
                edge_y += [y0, y1, None]

            fig = go.Figure()

            fig.add_trace(
                go.Scatter(
                    x=edge_x,
                    y=edge_y,
                    mode="lines",
                    line=dict(
                        width=1,
                        color="#8b91a5"
                    ),
                    hoverinfo="none",
                    name="Relationships"
                )
            )

            palette = {
                "condition": "#e76f51",
                "symptom": "#f4a261",
                "medication": "#2a9d8f",
                "treatment": "#52b788",
                "investigation": "#457b9d",
                "clinical_measure": "#8e7dbe",
                "workflow_action": "#bc6c25"
            }

            for kind in sorted({
                G.nodes[n]["kind"] for n in G.nodes
            }):

                group = [
                    n for n in G.nodes
                    if G.nodes[n]["kind"] == kind
                ]

                fig.add_trace(
                    go.Scatter(
                        x=[positions[n][0] for n in group],
                        y=[positions[n][1] for n in group],
                        mode="markers+text",
                        text=[
                            G.nodes[n]["label"]
                            for n in group
                        ],
                        textposition="top center",
                        marker=dict(
                            size=19,
                            color=palette.get(
                                kind,
                                "#78909c"
                            ),
                            line=dict(
                                width=1,
                                color="white"
                            )
                        ),
                        name=kind,
                        customdata=group,
                        hovertemplate=(
                            "%{text}<br>Type: "
                            + kind
                            + "<extra></extra>"
                        )
                    )
                )

            fig.update_layout(
                height=650,
                template="plotly_dark",
                showlegend=True,
                margin=dict(
                    l=10,
                    r=10,
                    t=20,
                    b=10
                ),
                xaxis=dict(visible=False),
                yaxis=dict(visible=False),
                legend_title="Concept type"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.markdown("**Node categories**")

            st.write(
                " · ".join(
                    sorted({
                        n["entity_type"]
                        for n in nodes
                    })
                )
            )

            if edges:

                st.markdown(
                    "**Evidence-backed graph relationships**"
                )

                edge_table = [
                    {
                        "From": e["source"],
                        "Relationship": e["relation"],
                        "To": e["target"],
                        "Source": e["document"],
                        "Page": e["page"] or "N/A"
                    }
                    for e in edges
                ]

                st.dataframe(
                    pd.DataFrame(edge_table),
                    use_container_width=True,
                    hide_index=True
                )

                st.markdown(
                    "**Open source passage for a relationship**"
                )

                chosen = st.selectbox(
                    "Relationship evidence",
                    range(len(edges)),
                    format_func=lambda i: (
                        f"{edges[i]['source']} — "
                        f"{edges[i]['relation']} — "
                        f"{edges[i]['target']}"
                    )
                )

                e = edges[chosen]

                st.info(
                    f"{e['document']} | Page {e['page'] or 'N/A'}"
                )

                st.write(e["content"])

            else:

                st.info(
                    "No stored relationships for this selection yet. "
                    "Ingest more relevant guideline text."
                )

        else:

            st.info(
                "No graph nodes are available for this selection."
            )

        with st.expander("Concept frequency summary"):

            st.dataframe(
                pd.DataFrame(summary["top"]),
                use_container_width=True,
                hide_index=True
            )

        with st.expander("Relationship type summary"):

            st.dataframe(
                pd.DataFrame(summary["relation_types"]),
                use_container_width=True,
                hide_index=True
            )

    else:

        st.info(
            "The graph is empty. Upload and process ICMR guideline PDFs "
            "in the Knowledge base tab."
        )

    st.caption(
        "Relationship extraction uses transparent text patterns. "
        "Typed edges are hypotheses grounded in a cited passage, "
        "not a validated clinical ontology. Co-mention edges only "
        "indicate that terms occur together in a passage; they do "
        "not establish causation or treatment recommendations."
    )
```