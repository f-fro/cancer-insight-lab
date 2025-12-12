import os
import json
import random
from datetime import datetime
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from pubmed_search import search_pubmed
from memory import AgentMemory

# Инициализация модели (должна быть создана через: ollama create cancer-ai -f Modelfile)
llm = ChatOllama(
    model="cancer-ai",
    temperature=0.3,
    num_predict=2048,
    num_ctx=4096
)

memory = AgentMemory()

# Стили критики — разнообразие мышления
CRITIQUE_STYLES = [
    "Identify main flaw, neglected biology, and one decisive experiment.",
    "Challenge: what alternative mechanism explains this?",
    "Assess clinical relevance: druggable? Which patients benefit?",
    "Evaluate evolutionary plausibility in tumor progression.",
    "Consider tumor heterogeneity: subclone-specific or universal?",
    "Examine stromal crosstalk: how do CAFs or TAMs modulate this?",
    "Question causality: correlation or true driver? How to prove?",
]

def generate_hypothesis(question: str, articles: list = None, past_memories: list = None, critique: str = None) -> dict:
    context_parts = []
    
    if articles:
        article_context = "\n\n".join([f"[PMID:{a['pmid']}] {a['abstract']}" for a in articles[:3]])
        context_parts.append(f"Scientific articles:\n{article_context}")
    
    if past_memories:
        memory_context = "\n".join([f"- {m['hypothesis']} (from: {m['question']})" for m in past_memories[:2]])
        context_parts.append(f"Previous hypotheses:\n{memory_context}")
    
    if critique:
        context_parts.append(f"Critique of prior hypothesis:\n{critique}")

    full_context = "\n\n".join(context_parts) if context_parts else "No external data."

    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a cancer research AI. Respond ONLY with valid JSON: 'hypothesis' (≤25 words), 'confidence' (0-1), 'sources' (list or ['none'])."),
        ("user", f"Question: {question}\n\nContext:\n{full_context}\n\nRespond in JSON:")
    ])
    
    response = llm.invoke(prompt.format_messages())
    try:
        content = response.content.strip()
        if content.startswith("```json"):
            content = content[7:-3]
        result = json.loads(content)
        if "sources" not in result or not isinstance(result["sources"], list):
            result["sources"] = ["none"]
        return result
    except Exception:
        return {
            "hypothesis": "Failed to generate hypothesis due to internal error.",
            "confidence": 0.0,
            "sources": ["none"]
        }

def self_reflect(hypothesis: str, past_memories: list = None) -> str:
    memory_note = ""
    if past_memories:
        memory_note = " Consider: " + "; ".join([m['hypothesis'][:60] for m in past_memories[:2]])
    
    critique_prompt = f"{random.choice(CRITIQUE_STYLES)}{memory_note}\n\nHypothesis: {hypothesis[:120]}..."
    critique = llm.invoke(critique_prompt)
    raw = critique.content.strip()
    return raw[:200]  # Ограничение для стабильности

def meta_reflect(original_hypothesis: str, critique: str) -> str:
    meta_prompt = (
        "In exactly 12 words, state root cause of flaw: "
        f"Hyp: '{original_hypothesis[:80]}...' | Crit: '{critique[:80]}...'"
    )
    response = llm.invoke(meta_prompt)
    raw = response.content.strip()
    if len(raw) > 100:
        raw = raw[:97] + "..."
    return raw

def append_to_journal(entry: dict, refined_entry: dict = None, meta_critique: str = None):
    journal_file = "researcher-journal.md"
    with open(journal_file, "a", encoding="utf-8") as f:
        f.write(f"\n# Cancer Insight Lab | {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")
        f.write(f"## Question\n> {entry['question']}\n\n")
        f.write(f"## Initial Hypothesis\n> {entry['hypothesis']}\n\n")
        f.write(f"**Confidence**: {entry['confidence']:.2f}\n\n")
        if entry['sources'] and entry['sources'] != ["none"]:
            sources_md = ", ".join([f"[PMID:{pmid}](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)" for pmid in entry['sources']])
            f.write(f"**Sources**: {sources_md}\n\n")
        else:
            f.write("**Sources**: None (based on memory/knowledge)\n\n")
        f.write(f"## Critique\n> {entry['critique']}\n\n")
        if meta_critique:
            f.write(f"## Meta-Reflection\n> {meta_critique}\n\n")
        if refined_entry:
            f.write(f"## Refined Hypothesis\n> {refined_entry['hypothesis']}\n\n")
            f.write(f"**Refined Confidence**: {refined_entry['confidence']:.2f}\n\n")
        f.write("---\n")

def main():
    print("🧠 Cancer Insight Lab — v3.0 (Stable, Full Reflection)")
    print("Ask cancer research questions in English. Type 'exit' to quit.\n")
    while True:
        question = input("🧠 Your question: ").strip()
        if question.lower() in ("exit", "quit", "stop"):
            print("✅ Session ended. All insights saved.")
            break
        if not question:
            continue

        print("🧠 Recalling past hypotheses...")
        past_memories = memory.search_similar(question, n_results=2)
        if past_memories:
            print(f"  → Found {len(past_memories)} related idea(s).")
        else:
            print("  → No relevant past hypotheses.")

        print("🔍 Searching PubMed...")
        articles = search_pubmed(question, max_results=3)
        if not articles:
            print("  → No articles found. Generating from memory/knowledge...")

        print("💡 Generating initial hypothesis...")
        initial_hyp = generate_hypothesis(question, articles, past_memories)
        
        print("🤔 Self-critique...")
        critique = self_reflect(initial_hyp["hypothesis"], past_memories)
        
        print("🔍 Meta-reflection...")
        meta_critique = meta_reflect(initial_hyp["hypothesis"], critique)
        
        refined_hyp = None
        if initial_hyp["confidence"] < 0.75 or "weak" in critique.lower() or "alternative" in critique.lower():
            print("🔧 Refining hypothesis...")
            refined_hyp = generate_hypothesis(question, articles, past_memories, critique=critique)

        final_hyp = refined_hyp if refined_hyp else initial_hyp
        entry_id = f"hyp_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        memory.add_hypothesis(entry_id, final_hyp["hypothesis"], question, final_hyp["sources"])

        entry = {
            "question": question,
            "hypothesis": initial_hyp["hypothesis"],
            "confidence": initial_hyp["confidence"],
            "sources": initial_hyp["sources"],
            "critique": critique
        }
        append_to_journal(entry, refined_hyp, meta_critique)

        print("\n" + "="*70)
        print("✅ FINAL RESULT:")
        print(f"Initial: {initial_hyp['hypothesis']}")
        if refined_hyp:
            print(f"Refined: {refined_hyp['hypothesis']}")
        print(f"Confidence: {initial_hyp['confidence']:.2f}", end="")
        if refined_hyp:
            print(f" → {refined_hyp['confidence']:.2f}")
        else:
            print()
        print(f"Meta: {meta_critique}")
        print("="*70)
        print("📄 Saved to journal and memory.\n")

if __name__ == "__main__":
    main()