def generate_answer(question, passages, provider="Extractive (no API)", api_key="", model="", audience="Clinician / medical student"):
    if not passages:
        return "I could not find relevant evidence in the indexed ICMR documents. Upload the relevant official STW/guideline or rephrase the question."
    context = "\n\n".join(
        f"[Source {i+1}: {p['document']}, page {p.get('page') or 'not available'}]\n{p['text']}"
        for i, p in enumerate(passages)
    )
    if provider == "Extractive (no API)":
        return ("**Evidence summary (extractive):**\n\n" +
                "\n\n".join(f"- {p['text']}" for p in passages[:3]) +
                "\n\n*This summary is assembled from retrieved passages; verify details in the original source.*")
    prompt = f"""You are a clinical guideline retrieval assistant. Answer ONLY from the source excerpts below.
Do not invent diagnoses, drug doses, contraindications, thresholds, or recommendations.
If evidence is missing or conflicting, say so clearly. Preserve qualifiers and patient-group limitations.
Do not make an individual diagnosis or prescribe treatment. Cite claims inline as [Source 1], [Source 2].
Audience: {audience}
Question: {question}
SOURCE EXCERPTS:
{context}
Return: concise answer, relevant workflow steps (only if explicitly stated), important limitations, and source citations."""
    if not api_key:
        raise ValueError("Enter the selected provider API key, or choose Extractive mode.")
    if provider == "Groq":
        from groq import Groq
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=model or "openai/gpt-oss-120b",
            messages=[{"role": "system", "content": "Use only supplied clinical source excerpts. Never fabricate."},
                      {"role": "user", "content": prompt}],
            temperature=0.1
        )
        return response.choices[0].message.content
    if provider == "Gemini":
        from google import genai
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model or "gemini-2.0-flash", contents=prompt)
        return response.text
    raise ValueError("Unsupported provider.")
