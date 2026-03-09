from typing import Dict


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_hypothesis_scores(hypothesis: str, confidence: float, has_sources: bool, validated: bool) -> Dict[str, float]:
    text_len = len((hypothesis or "").split())
    novelty = clamp01(0.3 + min(text_len / 40.0, 0.4) + (0.2 if has_sources else 0.0))
    feasibility = clamp01(0.35 + (0.2 if validated else 0.0) + 0.35 * clamp01(confidence))
    clinical_impact = clamp01(0.25 + (0.25 if validated else 0.0) + 0.5 * clamp01(confidence))
    total_score = round((0.35 * novelty + 0.3 * feasibility + 0.35 * clinical_impact), 3)
    return {
        "novelty": round(novelty, 3),
        "feasibility": round(feasibility, 3),
        "impact": round(clinical_impact, 3),
        "total": total_score,
    }
