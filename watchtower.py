import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import os
import sys
import time

# Добавляем текущую папку в путь, чтобы импортировать agent
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agent import run_autonomous_cycle

MAX_INTERESTING_PER_CYCLE = int(os.getenv("CIL_MAX_INTERESTING_PER_CYCLE", "3"))
MAX_TOTAL_RUNTIME_MIN = int(os.getenv("CIL_MAX_TOTAL_RUNTIME_MIN", "0"))

def fetch_new_pubmed_articles(days=1):
    """Получает новые статьи из PubMed за последние N дней по ключевым словам."""
    date_from = (datetime.now() - timedelta(days=days)).strftime("%Y/%m/%d")
    # Ключевые слова: AXL, FRA1, меланома, иммунотерапия
    query = f'(("AXL"[Title/Abstract] OR "FRA1"[Title/Abstract]) AND ("melanoma" OR "immunotherapy" OR "resistance")) AND ("{date_from}"[PDAT] : "3000"[PDAT])'
    
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    params = {"db": "pubmed", "term": query, "retmax": 10, "retmode": "json"}
    headers = {"User-Agent": "CancerInsightLab/1.0 (research automation)"}

    try:
        resp = requests.get(f"{base_url}esearch.fcgi", params=params, headers=headers, timeout=10)
        resp.raise_for_status()
        payload = resp.json()
        ids = payload.get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []
        
        fetch_params = {"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}
        xml_resp = requests.get(f"{base_url}efetch.fcgi", params=fetch_params, headers=headers, timeout=10)
        xml_resp.raise_for_status()
        root = ET.fromstring(xml_resp.content)
        
        articles = []
        for article in root.findall(".//PubmedArticle"):
            try:
                pmid_node = article.find(".//PMID")
                title_node = article.find(".//ArticleTitle")
                abstract_nodes = article.findall(".//AbstractText")

                pmid = pmid_node.text.strip() if pmid_node is not None and pmid_node.text else "unknown"
                title = "".join(title_node.itertext()).strip() if title_node is not None else "No title"
                abstract_parts = ["".join(node.itertext()).strip() for node in abstract_nodes]
                abstract = " ".join([part for part in abstract_parts if part]) if abstract_parts else "No abstract"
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
    processed = 0
    found_interesting = False
    for art in articles:
        if is_interesting(art):
            found_interesting = True
            if processed >= MAX_INTERESTING_PER_CYCLE:
                print(f"  ⏹ Reached MAX_INTERESTING_PER_CYCLE={MAX_INTERESTING_PER_CYCLE}.")
                break
            processed += 1
            print(f"  ✅ Interesting finding: {art['title'][:70]}...")
            
            # Формируем вопрос на основе новой статьи
            question = f"Does new evidence (PMID:{art['pmid']}) support or contradict existing hypotheses about AXL and immune response in melanoma?"
            
            # Запускаем автономный цикл с этим вопросом
            try:
                run_autonomous_cycle(question=question)
                print(f"  🧪 Full analysis cycle completed for PMID:{art['pmid']}.")
            except Exception as e:
                print(f"  ❌ Error in analysis cycle: {e}")
    
    if not found_interesting:
        print("  → No significant new findings today.")


def run_continuous(interval_minutes: int = 60, max_cycles: int = 0):
    """Run watchtower in a 24/7 loop until stop signal or max cycles reached."""
    stop_file = os.getenv("CIL_WATCHTOWER_STOP_FILE", ".watchtower.stop")
    cycle = 0
    started_at = time.time()
    print(f"🔁 [Watchtower] Continuous mode started. Interval: {interval_minutes} min")
    print(f"🛑 [Watchtower] Create '{stop_file}' to stop gracefully.")

    while True:
        if os.path.exists(stop_file):
            print(f"🛑 [Watchtower] Stop file detected: {stop_file}. Exiting.")
            break

        cycle += 1
        print(f"\n===== [Watchtower] Cycle {cycle} | {datetime.now().isoformat(timespec='seconds')} =====")
        try:
            main()
        except Exception as e:
            print(f"❌ [Watchtower] Unhandled cycle error: {e}")

        if max_cycles > 0 and cycle >= max_cycles:
            print(f"✅ [Watchtower] Reached max_cycles={max_cycles}. Exiting.")
            break

        if MAX_TOTAL_RUNTIME_MIN > 0 and (time.time() - started_at) >= MAX_TOTAL_RUNTIME_MIN * 60:
            print(f"✅ [Watchtower] Reached MAX_TOTAL_RUNTIME_MIN={MAX_TOTAL_RUNTIME_MIN}. Exiting.")
            break

        sleep_seconds = max(10, interval_minutes * 60)
        print(f"⏳ [Watchtower] Sleeping {sleep_seconds} seconds before next cycle...")
        time.sleep(sleep_seconds)

if __name__ == "__main__":
    if "--loop" in sys.argv:
        interval = int(os.getenv("CIL_WATCHTOWER_INTERVAL_MIN", "60"))
        max_cycles = int(os.getenv("CIL_WATCHTOWER_MAX_CYCLES", "0"))
        run_continuous(interval_minutes=interval, max_cycles=max_cycles)
    else:
        main()
