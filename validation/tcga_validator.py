import requests
import json
import os
from pathlib import Path

def validate_gene_correlation(gene1: str, gene2: str, cancer_type: str = "skcm") -> dict:
    """
    Validate correlation between two genes in TCGA via cBioPortal API
    Returns: {correlation: float, p_value: float, n: int, plot_url: str}
    """
    # cBioPortal REST API endpoint
    url = "https://www.cbioportal.org/api/molecular-profiles"
    
    # Step 1: Get molecular profile ID (mRNA)
    params = {"projection": "SUMMARY", "pageSize": 1000}
    response = requests.get(url, params=params)
    profiles = response.json()
    
    mrna_profile = None
    for p in profiles:
        if p["studyId"] == f"tcga_{cancer_type}" and "rna_seq" in p["molecularProfileId"]:
            mrna_profile = p["molecularProfileId"]
            break
    
    if not mrna_profile:
        return {"error": f"No mRNA profile found for {cancer_type}"}
    
    # Step 2: Fetch correlation
    corr_url = f"https://www.cbioportal.org/api/molecular-profiles/{mrna_profile}/correlations"
    corr_data = {
        "genes": [gene1, gene2],
        "sampleListId": f"tcga_{cancer_type}_all"
    }
    corr_resp = requests.post(corr_url, json=corr_data)
    
    if corr_resp.status_code != 200:
        return {"error": "Correlation API failed"}
    
    result = corr_resp.json()[0]  # Assume first result
    return {
        "gene1": gene1,
        "gene2": gene2,
        "correlation": result.get("value", 0.0),
        "p_value": result.get("pValue", 1.0),
        "sample_size": result.get("sampleCount", 0),
        "cancer_type": cancer_type.upper()
    }

def generate_validation_report(validation_result: dict, output_dir: str = "validation") -> str:
    """Generate markdown report and save plot placeholder"""
    Path(output_dir).mkdir(exist_ok=True)
    
    # In real use: generate plot via matplotlib and save as PNG
    # For now: mock plot path
    plot_path = f"{output_dir}/{validation_result['gene1']}_vs_{validation_result['gene2']}.png"
    
    # Create markdown content
    md = f"""
## Validation Report: {validation_result['gene1']} vs {validation_result['gene2']}

- **Cancer type**: {validation_result['cancer_type']}
- **Sample size**: n = {validation_result['sample_size']}
- **Correlation (Spearman)**: r = {validation_result['correlation']:.2f}
- **p-value**: {validation_result['p_value']:.3f}

![Correlation Plot]({plot_path})
"""
    
    report_path = f"{output_dir}/report_{validation_result['gene1']}_vs_{validation_result['gene2']}.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(md.strip())
    
    return report_path