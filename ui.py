import streamlit as st
import re
import os
from datetime import datetime

# 🧠 Page config
st.set_page_config(
    page_title="Cancer Insight Lab",
    page_icon="🧬",
    layout="wide"
)

st.title("🧬 Cancer Insight Lab")
st.markdown("### A reflexive AI researcher for generating and refining oncology hypotheses")

# 📖 Load journal
def parse_journal():
    if not os.path.exists("researcher-journal.md"):
        return []
    
    with open("researcher-journal.md", "r", encoding="utf-8") as f:
        content = f.read()
    
    # Split entries by header
    entries_raw = content.split("\n# Cancer Insight Lab | ")
    entries = []
    for raw in entries_raw[1:]:  # Skip empty first element
        try:
            lines = raw.strip().split("\n")
            timestamp = lines[0].split(" | ")[0]  # "2025-04-06 18:42"
            question = ""
            hypothesis = ""
            refined = ""
            critique = ""
            meta = ""
            confidence = "N/A"
            
            # Extract data
            for i, line in enumerate(lines):
                if line.startswith("## Question"):
                    if i+1 < len(lines) and lines[i+1].startswith("> "):
                        question = lines[i+1][2:]
                elif line.startswith("## Initial Hypothesis"):
                    if i+1 < len(lines) and lines[i+1].startswith("> "):
                        hypothesis = lines[i+1][2:]
                elif line.startswith("## Refined Hypothesis"):
                    if i+1 < len(lines) and lines[i+1].startswith("> "):
                        refined = lines[i+1][2:]
                elif line.startswith("**Confidence**"):
                    conf_match = re.search(r"(\d+\.\d+)", line)
                    if conf_match:
                        confidence = conf_match.group(1)
                elif line.startswith("## Critique"):
                    if i+1 < len(lines) and lines[i+1].startswith("> "):
                        critique = lines[i+1][2:]
                elif line.startswith("## Meta-Reflection"):
                    if i+1 < len(lines) and lines[i+1].startswith("> "):
                        meta = lines[i+1][2:]
            
            entries.append({
                "timestamp": timestamp,
                "question": question,
                "hypothesis": hypothesis,
                "refined": refined,
                "confidence": confidence,
                "critique": critique,
                "meta": meta
            })
        except Exception as e:
            continue  # Skip corrupted entries
    return entries

# 🔍 Search
entries = parse_journal()
search_query = st.text_input("🔍 Search hypotheses by keyword (e.g., AXL, Tregs, melanoma):")

# 📊 Filter
filtered_entries = []
for e in entries:
    text = " ".join([
        e["question"], e["hypothesis"], e["refined"], e["critique"], e["meta"]
    ]).lower()
    if not search_query or search_query.lower() in text:
        filtered_entries.append(e)

# 📋 Display
if not filtered_entries:
    st.info("No entries found. Run `agent.py` and ask some questions!")
else:
    st.success(f"Found {len(filtered_entries)} entries")
    
    # Sort from newest to oldest
    filtered_entries.sort(key=lambda x: x["timestamp"], reverse=True)
    
    for entry in filtered_entries:
        with st.expander(f"⏰ {entry['timestamp']} | ❓ {entry['question'][:80]}..."):
            st.markdown(f"**Question**: {entry['question']}")
            st.markdown(f"**Initial Hypothesis**: {entry['hypothesis']}")
            if entry['refined']:
                st.markdown(f"**Refined Hypothesis**: {entry['refined']}")
            st.markdown(f"**Confidence**: {entry['confidence']}")
            st.markdown(f"**Critique**: {entry['critique']}")
            if entry['meta']:
                st.markdown(f"**Meta-Reflection**: {entry['meta']}")
            st.markdown("---")

# 💡 Instructions
st.sidebar.title("ℹ️ How to use")
st.sidebar.markdown("""
1. Run `agent.py` and ask questions.
2. Each hypothesis is saved to `researcher-journal.md`.
3. Come back here — the interface will load all entries automatically.
4. Search by keywords: **AXL**, **TAMs**, **resistance**, **melanoma**, etc.
""")

st.sidebar.markdown("---")
st.sidebar.markdown("🧠 **Cancer Insight Lab** — Open-source AI for scientific discovery")