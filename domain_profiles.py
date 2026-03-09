from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class DomainProfile:
    name: str
    system_prompt: str
    critique_styles: List[str]
    validation_keywords: List[str]
    expert_roles: List[str]


DOMAIN_PROFILES = {
    "oncology": DomainProfile(
        name="oncology",
        system_prompt=(
            "You are a cancer research AI. Respond ONLY with valid JSON: "
            "'hypothesis' (≤25 words), 'confidence' (0-1), 'sources' (list or ['none'])."
        ),
        critique_styles=[
            "Identify main flaw, neglected biology, and one decisive experiment.",
            "Challenge: what alternative mechanism explains this?",
            "Assess clinical relevance: druggable? Which patients benefit?",
            "Evaluate evolutionary plausibility in tumor progression.",
            "Consider tumor heterogeneity: subclone-specific or universal?",
            "Examine stromal crosstalk: how do CAFs or TAMs modulate this?",
            "Question causality: correlation or true driver? How to prove?",
        ],
        validation_keywords=["AXL", "T-cell", "CD8", "immune", "infiltration", "suppression"],
        expert_roles=["clinician", "biostatistician", "pathologist"],
    ),
    "biomedical": DomainProfile(
        name="biomedical",
        system_prompt=(
            "You are a biomedical research AI. Respond ONLY with valid JSON: "
            "'hypothesis' (≤25 words), 'confidence' (0-1), 'sources' (list or ['none'])."
        ),
        critique_styles=[
            "Identify confounders and propose one decisive falsification experiment.",
            "Test translational relevance and patient stratification assumptions.",
            "Challenge mechanism with at least one alternative pathway.",
        ],
        validation_keywords=["biomarker", "expression", "inflammation", "receptor", "immune"],
        expert_roles=["clinician", "biostatistician"],
    ),
    "general_research": DomainProfile(
        name="general_research",
        system_prompt=(
            "You are a scientific reasoning AI. Respond ONLY with valid JSON: "
            "'hypothesis' (≤25 words), 'confidence' (0-1), 'sources' (list or ['none'])."
        ),
        critique_styles=[
            "Find the strongest alternative explanation and one disambiguating experiment.",
            "Assess evidence quality, assumptions, and missing measurements.",
            "Evaluate feasibility, impact, and failure modes.",
        ],
        validation_keywords=["experiment", "causal", "correlation", "risk", "impact"],
        expert_roles=["methodologist", "statistician"],
    ),
}


def get_domain_profile(name: str) -> DomainProfile:
    return DOMAIN_PROFILES.get((name or "").strip().lower(), DOMAIN_PROFILES["oncology"])
