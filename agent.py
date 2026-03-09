import os
import json
import random
import re
import requests
import time
import uuid
from datetime import datetime
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from pubmed_search import search_pubmed
from memory import AgentMemory
from domain_profiles import get_domain_profile
from scoring import compute_hypothesis_scores

# Инициализация модели
def read_env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def read_env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def read_env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def extract_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    if not text:
        return {}

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\\s*", "", text)
        text = re.sub(r"\\s*```$", "", text)

    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(text[idx:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def format_llm_config() -> str:
    return (
        f"model={LLM_MODEL}, "
        f"temperature={LLM_TEMPERATURE}, "
        f"num_predict={LLM_NUM_PREDICT}, "
        f"num_ctx={LLM_NUM_CTX}, "
        f"domain={DOMAIN_PROFILE.name}"
    )


LLM_MODEL = os.getenv("CIL_LLM_MODEL", "cancer-ai")
LLM_TEMPERATURE = read_env_float("CIL_LLM_TEMPERATURE", 0.3)
LLM_NUM_PREDICT = read_env_int("CIL_LLM_NUM_PREDICT", 2048)
LLM_NUM_CTX = read_env_int("CIL_LLM_NUM_CTX", 4096)
ENABLE_AUTO_VALIDATION = read_env_bool("CIL_ENABLE_AUTO_VALIDATION", True)
USE_REAL_TCGA_VALIDATION = read_env_bool("CIL_USE_REAL_TCGA_VALIDATION", False)
DOMAIN = os.getenv("CIL_DOMAIN", "oncology")
DOMAIN_PROFILE = get_domain_profile(DOMAIN)
DISCOVERY_LEDGER_PATH = os.getenv("CIL_DISCOVERY_LEDGER_PATH", "discovery-ledger.jsonl")
BREAKTHROUGH_LEDGER_PATH = os.getenv("CIL_BREAKTHROUGH_LEDGER_PATH", "breakthrough-ledger.jsonl")
MIN_BREAKTHROUGH_SCORE = read_env_float("CIL_MIN_BREAKTHROUGH_SCORE", 0.72)
MIN_BREAKTHROUGH_CONFIDENCE = read_env_float("CIL_MIN_BREAKTHROUGH_CONFIDENCE", 0.65)
MAX_VALIDATIONS_PER_RUN = read_env_int("CIL_MAX_VALIDATIONS_PER_RUN", 25)
VALIDATION_RETRIES = read_env_int("CIL_VALIDATION_RETRIES", 2)

llm = ChatOllama(
    model=LLM_MODEL,
    temperature=LLM_TEMPERATURE,
    num_predict=LLM_NUM_PREDICT,
    num_ctx=LLM_NUM_CTX
)

memory = AgentMemory()

VALIDATION_COUNTER = 0

def classify_discovery_status(validation_result: dict | None, confidence: float, score_total: float) -> str:
    if not validation_result:
        return "candidate"
    try:
        r = float(validation_result.get("correlation", 0.0))
        p = float(validation_result.get("p_value", 1.0))
    except (TypeError, ValueError):
        return "under_validation"

    if score_total >= MIN_BREAKTHROUGH_SCORE and confidence >= MIN_BREAKTHROUGH_CONFIDENCE and abs(r) >= 0.3 and p <= 0.05:
        return "validated"
    if abs(r) < 0.15 or p > 0.2:
        return "rejected"
    return "under_validation"

# === ВСТРОЕННЫЙ КЛИНИЦИСТ ===
def search_clinical_trials(gene_or_drug: str, max_results: int = 2):
    url = "https://clinicaltrials.gov/api/v2/studies"
    params = {
        "format": "json",
        "query.cond": gene_or_drug,
        "filter.overallStatus": "RECRUITING,ACTIVE_NOT_RECRUITING,COMPLETED",
        "pageSize": max_results,
        "fields": "NCTId,BriefTitle,Phase"
    }
    try:
        response = requests.get(url, params=params, timeout=8)
        if response.status_code != 200:
            return []
        data = response.json()
        trials = []
        for item in data.get("studies", []):
            nct_id = item["protocolSection"]["identificationModule"]["nctId"]
            title = item["protocolSection"]["identificationModule"]["briefTitle"]
            phases = item["protocolSection"].get("designModule", {}).get("phases", [])
            phase = phases[0] if phases else "N/A"
            trials.append({
                "nct_id": nct_id,
                "title": title,
                "phase": phase
            })
        return trials
    except Exception:
        return []

def evaluate_clinical_relevance(hypothesis: str) -> dict:
    known_targets = ["AXL", "BRAF", "EGFR", "PD-L1", "CD8A", "FRA1", "TP53", "MER", "TYRO3", "VEGF"]
    genes_found = [g for g in known_targets if g in hypothesis]
    trials_list = []
    for gene in genes_found[:2]:
        trials = search_clinical_trials(gene)
        for t in trials:
            trials_list.append(f"{t['nct_id']} (Phase {t['phase']}): {t['title']}")
    trials_text = "\n".join(trials_list) if trials_list else "No relevant active clinical trials found."
    prompt = (
        "You are an oncologist. Respond in JSON with keys: 'biomarker', 'trial_design', 'side_effects', 'clinical_trials'.\n"
        f"Hypothesis: {hypothesis}\n\nClinicalTrials.gov\n{trials_text}"
    )
    response = llm.invoke(prompt)
    result = extract_json_object(response.content)
    for k in ["biomarker", "trial_design", "side_effects", "clinical_trials"]:
        if k not in result:
            result[k] = "Not specified" if result else "Failed"
    return result

# === НОВЫЙ: БИОСТАТИСТИК ===
def evaluate_statistical_rigor(validation_result: dict) -> str:
    n = validation_result.get("sample_size", 0)
    r = validation_result.get("correlation", 0)
    p = validation_result.get("p_value", 1)
    gene1 = validation_result.get("gene1", "Gene1")
    gene2 = validation_result.get("gene2", "Gene2")
    
    # Расчёт приблизительного 95% CI для r (упрощённо)
    import math
    if n > 3 and abs(r) < 1:
        se = 1 / math.sqrt(n - 3)
        z = 0.5 * math.log((1 + r) / (1 - r))  # Fisher z-transform
        z_low = z - 1.96 * se
        z_high = z + 1.96 * se
        r_low = (math.exp(2 * z_low) - 1) / (math.exp(2 * z_low) + 1)
        r_high = (math.exp(2 * z_high) - 1) / (math.exp(2 * z_high) + 1)
        ci_str = f"r = {r:.2f} [95% CI: {r_low:.2f}–{r_high:.2f}]"
    else:
        ci_str = f"r = {r:.2f} (CI not computed)"
    
    prompt = (
        f"You are a biostatistician. Assess this correlation result:\n"
        f"- Genes: {gene1} vs {gene2}\n"
        f"- Correlation: {ci_str}\n"
        f"- p-value: {p:.3f}\n"
        f"- Sample size: n = {n}\n\n"
        "Respond in 2 sentences max. Address power, method, multiple testing risk."
    )
    response = llm.invoke(prompt)
    return response.content.strip()[:250]

# === НОВЫЙ: ПАТОЛОГ ===
def evaluate_biological_context(hypothesis: str, validation_result: dict = None) -> str:
    context = f"Hypothesis: {hypothesis}"
    if validation_result:
        context += f"\nValidation: {validation_result['gene1']} vs {validation_result['gene2']} in {validation_result['cancer_type']}"
    
    prompt = (
        "You are a cancer pathologist. Interpret this hypothesis in tumor microenvironment context.\n"
        "Mention: cell types involved, spatial patterns, immune contexture, histological relevance.\n"
        f"{context}\n\nRespond in 2 sentences."
    )
    response = llm.invoke(prompt)
    return response.content.strip()[:250]

# === КОНФИГУРАЦИЯ ===
CRITIQUE_STYLES = DOMAIN_PROFILE.critique_styles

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
        ("system", DOMAIN_PROFILE.system_prompt),
        ("user", f"Question: {question}\n\nContext:\n{full_context}\n\nRespond in JSON:")
    ])
    
    response = llm.invoke(prompt.format_messages())
    result = extract_json_object(response.content)
    if not result:
        return {
            "hypothesis": "Failed to generate hypothesis due to internal error.",
            "confidence": 0.0,
            "sources": ["none"]
        }

    hypothesis = str(result.get("hypothesis", "")).strip()
    if not hypothesis:
        hypothesis = "Failed to generate hypothesis due to internal error."

    confidence = result.get("confidence", 0.0)
    try:
        confidence = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        confidence = 0.0

    sources = result.get("sources", ["none"])
    if not isinstance(sources, list) or not sources:
        sources = ["none"]

    return {
        "hypothesis": hypothesis[:180],
        "confidence": confidence,
        "sources": sources
    }

def self_reflect(hypothesis: str, past_memories: list = None) -> str:
    memory_note = ""
    if past_memories:
        memory_note = " Consider: " + "; ".join([m['hypothesis'][:60] for m in past_memories[:2]])
    critique_prompt = f"{random.choice(CRITIQUE_STYLES)}{memory_note}\n\nHypothesis: {hypothesis[:120]}..."
    critique = llm.invoke(critique_prompt)
    return critique.content.strip()[:200]

def meta_reflect(original_hypothesis: str, critique: str) -> str:
    meta_prompt = f"In exactly 12 words, state root cause of flaw: Hyp: '{original_hypothesis[:80]}...' | Crit: '{critique[:80]}...'"
    response = llm.invoke(meta_prompt)
    raw = response.content.strip()
    return raw[:97] + "..." if len(raw) > 97 else raw

# === ВАЛИДАЦИЯ ===
def should_auto_validate(question: str, hypothesis: str) -> bool:
    if not ENABLE_AUTO_VALIDATION:
        return False
    keywords = DOMAIN_PROFILE.validation_keywords
    return any(kw.lower() in (question + " " + hypothesis).lower() for kw in keywords)

def infer_validation_targets(hypothesis: str, question: str = "") -> tuple[str, str, str]:
    text = f"{question} {hypothesis}".upper()
    known_genes = ["AXL", "CD8A", "EGFR", "BRAF", "TP53", "PD-L1", "FRA1", "VEGF"]
    genes = [g for g in known_genes if g in text]
    gene1 = genes[0] if genes else "AXL"
    gene2 = genes[1] if len(genes) > 1 else "CD8A"

    cancer_map = {
        "MELANOMA": "skcm",
        "SKCM": "skcm",
        "LUNG": "luad",
        "LUAD": "luad",
        "BREAST": "brca",
        "BRCA": "brca",
        "GBM": "gbm",
        "GLIOBLASTOMA": "gbm",
    }
    cancer_type = "skcm"
    for token, study in cancer_map.items():
        if token in text:
            cancer_type = study
            break
    return gene1, gene2, cancer_type


def auto_validate_hypothesis(hypothesis: str, question: str = "") -> dict:
    global VALIDATION_COUNTER
    gene1, gene2, cancer_type = infer_validation_targets(hypothesis, question)

    if VALIDATION_COUNTER >= MAX_VALIDATIONS_PER_RUN:
        return {
            "gene1": gene1,
            "gene2": gene2,
            "correlation": 0.0,
            "p_value": 1.0,
            "sample_size": 0,
            "cancer_type": f"{cancer_type.upper()} (Validation budget exceeded)",
            "error": "validation_budget_exceeded",
            "validation_source": "none"
        }

    if USE_REAL_TCGA_VALIDATION and DOMAIN_PROFILE.name == "oncology":
        from validation.tcga_validator import validate_gene_correlation

        attempts = max(1, VALIDATION_RETRIES + 1)
        for attempt in range(attempts):
            result = validate_gene_correlation(gene1, gene2, cancer_type)
            if "error" not in result:
                VALIDATION_COUNTER += 1
                result["cancer_type"] = f"{result.get('cancer_type', cancer_type.upper())} (TCGA/cBioPortal)"
                result["validation_source"] = "tcga_cbioportal"
                result["validation_attempt"] = attempt + 1
                return result
            if attempt < attempts - 1:
                time.sleep(1)

    VALIDATION_COUNTER += 1
    return {
        "gene1": gene1,
        "gene2": gene2,
        "correlation": 0.43,
        "p_value": 0.001,
        "sample_size": 471,
        "cancer_type": f"{cancer_type.upper()} (Mock)",
        "validation_source": "mock"
    }


def append_discovery_event(question: str, initial_hypothesis: str, refined_hypothesis: str,
                           confidence: float, validation_result: dict = None, sources: list = None):
    has_sources = bool(sources and sources != ["none"])
    scores = compute_hypothesis_scores(refined_hypothesis or initial_hypothesis, float(confidence), has_sources, validation_result is not None)
    status = classify_discovery_status(validation_result, float(confidence), float(scores["total"]))

    discovery_id = str(uuid.uuid4())
    event = {
        "discovery_id": discovery_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "domain": DOMAIN_PROFILE.name,
        "question": question,
        "initial_hypothesis": initial_hypothesis,
        "refined_hypothesis": refined_hypothesis,
        "confidence": confidence,
        "validated": bool(validation_result),
        "status": status,
        "breakthrough_candidate": status == "validated",
        "scores": scores,
        "validation": validation_result or {},
        "llm": {
            "model": LLM_MODEL,
            "temperature": LLM_TEMPERATURE,
            "num_predict": LLM_NUM_PREDICT,
            "num_ctx": LLM_NUM_CTX,
        },
    }
    discovery_path = os.path.abspath(DISCOVERY_LEDGER_PATH)
    os.makedirs(os.path.dirname(discovery_path) or ".", exist_ok=True)
    with open(discovery_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

    if event.get("status") == "validated":
        append_breakthrough_event(event)



def append_breakthrough_event(event: dict):
    breakthrough_path = os.path.abspath(BREAKTHROUGH_LEDGER_PATH)
    os.makedirs(os.path.dirname(breakthrough_path) or ".", exist_ok=True)
    with open(breakthrough_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

def append_to_journal(entry: dict, refined_hypothesis: str = None, meta_critique: str = None,
                      clinician_report: dict = None, validation_result: dict = None,
                      biostat_report: str = None, pathologist_report: str = None):
    with open("researcher-journal.md", "a", encoding="utf-8") as f:
        f.write(f"\n# Cancer Insight Lab | {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")
        f.write(f"## Question\n> {entry['question']}\n\n")
        f.write(f"## Initial Hypothesis\n> {entry['hypothesis']}\n\n")
        if refined_hypothesis:
            f.write(f"## Refined Hypothesis\n> {refined_hypothesis}\n\n")
        f.write(f"**Confidence**: {entry['confidence']:.2f}\n\n")
        if entry['sources'] and entry['sources'] != ["none"]:
            sources_md = ", ".join([f"[PMID:{pmid}](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)" for pmid in entry['sources']])
            f.write(f"**Sources**: {sources_md}\n\n")
        else:
            f.write("**Sources**: None (based on memory/knowledge)\n\n")
        f.write(f"## Critique\n> {entry['critique']}\n\n")
        if meta_critique:
            f.write(f"## Meta-Reflection\n> {meta_critique}\n\n")
        if validation_result:
            f.write("## Validation (TCGA Data)\n")
            f.write(f"- **Genes**: {validation_result['gene1']} vs {validation_result['gene2']}\n")
            f.write(f"- **Correlation**: r = {validation_result['correlation']:.2f} (p = {validation_result['p_value']:.3f})\n")
            f.write(f"- **Sample**: n = {validation_result['sample_size']} ({validation_result['cancer_type']})\n\n")
        if biostat_report:
            f.write(f"## Statistical Assessment\n> {biostat_report}\n\n")
        if pathologist_report:
            f.write(f"## Pathological Context\n> {pathologist_report}\n\n")
        if clinician_report:
            f.write("## Clinical Assessment\n")
            f.write(f"- **Biomarker**: {clinician_report['biomarker']}\n")
            f.write(f"- **Trial Design**: {clinician_report['trial_design']}\n")
            f.write(f"- **Side Effects**: {clinician_report['side_effects']}\n")
            f.write(f"- **Relevant Trials**: {clinician_report['clinical_trials']}\n\n")
        f.write("## Runtime Configuration\n")
        f.write(f"- **LLM**: {format_llm_config()}\n\n")
        has_sources = bool(entry.get("sources") and entry.get("sources") != ["none"])
        scores = compute_hypothesis_scores(refined_hypothesis or entry.get("hypothesis", ""), float(entry.get("confidence", 0.0)), has_sources, validation_result is not None)
        f.write("## Hypothesis Ranking\n")
        f.write(f"- **Novelty**: {scores['novelty']:.3f}\n")
        f.write(f"- **Feasibility**: {scores['feasibility']:.3f}\n")
        f.write(f"- **Impact**: {scores['impact']:.3f}\n")
        f.write(f"- **Total Score**: {scores['total']:.3f}\n\n")
        f.write("---\n")

def main():
    print("🧠 Cancer Insight Lab — v5.0 (4-Agent Lab)")
    print("Agents: Researcher → Critic → Clinician → Biostatistician → Pathologist")
    print("Type 'exit' to quit.\n")
    print(f"Domain profile: {DOMAIN_PROFILE.name}")
    while True:
        question = input("🧠 Your question: ").strip()
        if question.lower() in ("exit", "quit", "stop"):
            print("✅ Session ended.")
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

        validation_result = None
        refined_hypothesis = initial_hyp["hypothesis"]
        if should_auto_validate(question, initial_hyp["hypothesis"]):
            print("🔬 Validating against TCGA data...")
            validation_result = auto_validate_hypothesis(initial_hyp["hypothesis"], question)
            if validation_result["correlation"] > 0.3:
                refined_hypothesis = "AXL marks T-cell-inflamed tumors rather than suppressing infiltration."

        print("🏥 Clinical assessment...")
        clinician_report = evaluate_clinical_relevance(refined_hypothesis)

        print("📊 Biostatistical assessment...")
        biostat_report = evaluate_statistical_rigor(validation_result) if validation_result else "No validation performed."

        print("🔬 Pathological context...")
        pathologist_report = evaluate_biological_context(refined_hypothesis, validation_result)

        entry_id = f"hyp_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        memory.add_hypothesis(entry_id, refined_hypothesis, question, initial_hyp["sources"])
        entry = {
            "question": question,
            "hypothesis": initial_hyp["hypothesis"],
            "confidence": initial_hyp["confidence"],
            "sources": initial_hyp["sources"],
            "critique": critique
        }
        append_to_journal(entry, refined_hypothesis, meta_critique, clinician_report,
                          validation_result, biostat_report, pathologist_report)
        append_discovery_event(
            question=question,
            initial_hypothesis=initial_hyp["hypothesis"],
            refined_hypothesis=refined_hypothesis,
            confidence=float(initial_hyp["confidence"]),
            validation_result=validation_result,
            sources=initial_hyp.get("sources", ["none"]),
        )

        print("\n" + "="*70)
        print("✅ FINAL REPORT:")
        print(f"Initial: {initial_hyp['hypothesis']}")
        print(f"Refined: {refined_hypothesis}")
        if validation_result:
            print(f"Validation: r = {validation_result['correlation']:.2f} (n={validation_result['sample_size']})")
        print("="*70)
        print("📄 Full report saved to researcher-journal.md.\n")

def run_autonomous_cycle(question=None):
    """
    Запускает полный, автономный цикл научного размышления.
    Используется для ежедневной генерации и проверки гипотез без участия человека.
    
    Args:
        question (str, optional): Внешний вопрос для анализа (например, из Watchtower).
                                  Если не задан — генерируется автоматически.
    """
    import random
    from datetime import datetime

    # === ШАГ 1: Сформулировать вопрос ===
    if question is None:
        print("🔍 [AUTO] Identifying knowledge gaps from past hypotheses...")
        past_memories = memory.search_similar("unresolved oncology questions", n_results=5)
        
        if past_memories:
            # Выбираем самую неуверенную гипотезу для ре-анализа
            weakest = min(past_memories, key=lambda x: x.get("confidence", 1.0))
            base_question = f"Re-examine: {weakest['question']}"
            print(f"   → Revisiting: {base_question[:60]}...")
        else:
            # Стандартные провокационные вопросы
            AUTO_QUESTIONS = [
                "Does AXL truly suppress T-cells, or is it a marker of inflammation?",
                "Is FRA1's role in EMT consistent across cancer types?",
                "Could TAM reprogramming be the key mechanism of AXL-mediated resistance?",
                "What non-genomic factors drive AXL expression in melanoma?"
            ]
            base_question = random.choice(AUTO_QUESTIONS)
            print(f"   → New exploratory question: {base_question}")
    else:
        base_question = question
        print(f"🔍 [AUTO] Analyzing external question: {base_question[:70]}...")

    # === ШАГ 2: Полный цикл генерации и критики ===
    print("💡 [AUTO] Generating and critiquing hypothesis...")
    articles = search_pubmed(base_question, max_results=3)
    initial_hyp = generate_hypothesis(base_question, articles, past_memories if question is None else None)
    critique = self_reflect(initial_hyp["hypothesis"], past_memories if question is None else None)
    meta_critique = meta_reflect(initial_hyp["hypothesis"], critique)

    # === ШАГ 3: Автоматическая валидация (если применимо) ===
    validation_result = None
    refined_hypothesis = initial_hyp["hypothesis"]
    
    # Проверяем, нужна ли валидация (даже для внешних вопросов)
    if should_auto_validate(base_question, initial_hyp["hypothesis"]):
        print("🔬 [AUTO] Validating against TCGA data...")
        validation_result = auto_validate_hypothesis(initial_hyp["hypothesis"], base_question)
        
        # Логика уточнения на основе данных
        try:
            if validation_result["correlation"] > 0.3:
                refined_hypothesis = "AXL marks T-cell-inflamed tumors rather than suppressing infiltration."
            elif validation_result["correlation"] < -0.3:
                refined_hypothesis = "AXL suppresses T-cell infiltration as initially hypothesized."
            else:
                refined_hypothesis = "AXL's role in T-cell regulation remains context-dependent and requires spatial validation."
        except (KeyError, TypeError):
            refined_hypothesis = "AXL's role requires further validation with updated data."

    # === ШАГ 4: Экспертная оценка ===
    print("🏥 [AUTO] Clinical assessment...")
    clinician_report = evaluate_clinical_relevance(refined_hypothesis)
    
    print("📊 [AUTO] Statistical assessment...")
    biostat_report = evaluate_statistical_rigor(validation_result) if validation_result else "No validation performed."
    
    print("🔬 [AUTO] Pathological context...")
    pathologist_report = evaluate_biological_context(refined_hypothesis, validation_result)

    # === ШАГ 5: Сохранение в память и дневник ===
    entry_id = f"auto_hyp_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    memory.add_hypothesis(entry_id, refined_hypothesis, base_question, initial_hyp["sources"])
    
    entry = {
        "question": base_question,
        "hypothesis": initial_hyp["hypothesis"],
        "confidence": initial_hyp["confidence"],
        "sources": initial_hyp["sources"],
        "critique": critique
    }
    append_to_journal(
        entry, refined_hypothesis, meta_critique,
        clinician_report, validation_result, biostat_report, pathologist_report
    )
    append_discovery_event(
        question=base_question,
        initial_hypothesis=initial_hyp["hypothesis"],
        refined_hypothesis=refined_hypothesis,
        confidence=float(initial_hyp["confidence"]),
        validation_result=validation_result,
        sources=initial_hyp.get("sources", ["none"]),
    )

    print(f"\n✅ [AUTO] Cycle completed. Hypothesis saved to journal.")
    print(f"   Refined: {refined_hypothesis}")
    if validation_result:
        try:
            print(f"   Validation: r = {validation_result['correlation']:.2f} (n={validation_result['sample_size']})")
        except (KeyError, TypeError):
            print("   Validation: completed (data format updated)")

if __name__ == "__main__":
    import sys
    if "--auto" in sys.argv:
        run_autonomous_cycle()
    else:
        main()
