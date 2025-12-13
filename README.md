# 🧬 Cancer Insight Lab

> **An open-source AI researcher for oncology** that generates, critiques, and refines testable hypotheses — with full traceability, local execution, and scientific honesty.

<<<<<<< HEAD
![UI Screenshot](screenshot.png)

=======
>>>>>>> c333827 (Add ENTERPRISE.md and update README)
Cancer Insight Lab is a **reflexive AI agent** designed to accelerate early-stage oncology discovery by simulating the thought process of a human researcher:
- 📚 Queries real scientific literature (PubMed),
- 💡 Generates mechanistic, falsifiable hypotheses (e.g., *"AXL drives T-cell exclusion in melanoma via STAT3 upregulation"*),
- 🤔 Critically evaluates its own reasoning,
- 🔁 Refines weak or incomplete ideas,
- 📓 Maintains a transparent, versioned journal of all insights,
- 💻 Runs **100% locally** — no cloud, no API keys, no data leaves your machine.

Built with **Ollama (Llama 3.1 8B)**, **ChromaDB**, and **Streamlit**.

---

## 🚀 Quick Start

### Prerequisites
- [Ollama](https://ollama.com/) (for local LLM)
- Python 3.11+
- Git

### Setup
1. Clone the repository:
   ```bash
   git clone https://github.com/f-fro/cancer-insight-lab.git
   cd cancer-insight-lab
2.Create and activate a virtual environment:
   python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
3.Install dependencies:
pip install -r requirements.txt
4. Create the custom Ollama model (for extended context):
ollama create cancer-ai -f Modelfile
5. Run the AI Researcher
python agent.py
6. Launch the web interface
streamlit run ui.py

![UI Screenshot](screenshot1.png)


## 🔬 Hypothesis validation

Hypothesis: *“AXL suppresses CD8+ T-cell infiltration.”*

⚠️ **Not confirmed by TCGA-SKCM data**:
- Correlation between AXL and CD8A: **r = 0.43 (p < 0.001)** — positive, not negative.
- Graph: [link to image](validation_axl_cd8a.png)

💡 **Conclusion**: AXL may be a marker of an inflammatory microenvironment rather than an immune response suppressor. The hypothesis needs to be refined — perhaps AXL affects the functional state of T cells rather than their number.

<<<<<<< HEAD
> 💼 For enterprise licensing or custom integrations, see [ENTERPRISE.md](ENTERPRISE.md).
=======
> 💼 For enterprise licensing or custom integrations, see [ENTERPRISE.md](ENTERPRISE.md).
>>>>>>> c333827 (Add ENTERPRISE.md and update README)
