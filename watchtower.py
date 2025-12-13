import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import os
import sys

# Добавляем текущую папку в путь, чтобы импортировать agent
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agent import (
    run_autonomous_cycle,
    memory,
    search_pubmed
)

def fetch_new_pubmed_articles(days=1):
    """Получает новые статьи из PubMed за последние N дней по ключевым словам."""
    date_from = (datetime.now() - timedelta(days=days)).strftime("%Y/%m/%d")
    # Ключевые слова: AXL, FRA1, меланома, иммунотерапия
    query = f'(("AXL"[Title/Abstract] OR "FRA1"[Title/Abstract]) AND ("melanoma" OR "immunotherapy" OR "resistance")) AND ("{date_from}"[PDAT] : "3000"[PDAT])'
    
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    search_url = f"{base_url}esearch.fcgi?db=pubmed&term={query}&retmax=10&retmode=json"
    
    try:
        resp = requests.get(search_url, timeout=10).json()
        ids = resp.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []
        
        fetch_url = f"{base_url}efetch.fcgi?db=pubmed&id={','.join(ids)}&retmode=xml"
        xml_resp = requests.get(fetch_url, timeout=10)
        root = ET.fromstring(xml_resp.content)
        
        articles = []
        for article in root.findall(".//PubmedArticle"):
            try:
                pmid = article.find(".//PMID").text
                title = article.find(".//ArticleTitle").text or "No title"
                abstract_node = article.find(".//AbstractText")
                abstract = abstract_node.text if abstract_node is not None else "No abstract"
                articles.append({"pmid": pmid, "title": title, "abstract": abstract})
            except Exception:
                continue
        return articles
    except Exception as e:
        print(f"⚠️ [Watchtower] Error fetching PubMed: {e}")
        return []

def is_interesting(article):
    """Определяет, стоит ли запускать полный цикл анализа."""
    text = (article["title"] + " " + article["abstract"]).lower()
    
    # 1. Новые биологические связи
    if "glioblastoma" in text or "pancreatic" in text or "unexpected role" in text:
        return True
    
    # 2. Противоречие существующим гипотезам
    if "contradict" in text or "not associated" in text or "no correlation" in text:
        return True
    
    # 3. Связь с ключевыми генами (AXL, FRA1) и иммунным ответом
    if ("axl" in text or "fra1" in text) and ("t-cell" in text or "cd8" in text or "immune" in text):
        return True
    
    # 4. Новые механизмы резистентности
    if "resistance mechanism" in text or "adaptive resistance" in text:
        return True
    
    return False

def main():
    print("🔭 [Watchtower] Starting daily scan for new scientific insights...")
    
    # Шаг 1: Получить новые статьи
    articles = fetch_new_pubmed_articles(days=1)
    print(f"  → Found {len(articles)} new articles in PubMed.")
    
    # Шаг 2: Проверить каждую статью на "интересность"
    for art in articles:
        if is_interesting(art):
            print(f"  ✅ Interesting finding: {art['title'][:70]}...")
            
            # Формируем вопрос на основе новой статьи
            question = f"Does new evidence (PMID:{art['pmid']}) support or contradict existing hypotheses about AXL and immune response in melanoma?"
            
            # Запускаем автономный цикл с этим вопросом
            try:
                run_autonomous_cycle(question=question)
                print(f"  🧪 Full analysis cycle completed for PMID:{art['pmid']}.")
            except Exception as e:
                print(f"  ❌ Error in analysis cycle: {e}")
    
    if not any(is_interesting(art) for art in articles):
        print("  → No significant new findings today.")

if __name__ == "__main__":
    main()