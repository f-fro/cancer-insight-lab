import requests
import xml.etree.ElementTree as ET
import sys

def search_pubmed(query: str, max_results: int = 3):
    print(f"🔍 Ищу в PubMed: '{query}'")
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    
    # Шаг 1: Получить ID статей
    search_url = f"{base}esearch.fcgi?db=pubmed&term={query}&retmax={max_results}&retmode=json"
    try:
        resp = requests.get(search_url).json()
        ids = resp["esearchresult"]["idlist"]
        if not ids:
            print("❌ Статьи не найдены.")
            return []
    except Exception as e:
        print(f"Ошибка поиска: {e}")
        return []

    # Шаг 2: Получить детали
    fetch_url = f"{base}efetch.fcgi?db=pubmed&id={','.join(ids)}&retmode=xml"
    try:
        xml_data = requests.get(fetch_url).content
        root = ET.fromstring(xml_data)
    except Exception as e:
        print(f"Ошибка загрузки статей: {e}")
        return []

    articles = []
    for article in root.findall(".//PubmedArticle"):
        try:
            pmid = article.find(".//PMID").text
            title = article.find(".//ArticleTitle").text or "Без названия"
            abstract_node = article.find(".//AbstractText")
            abstract = abstract_node.text if abstract_node is not None and abstract_node.text else "Аннотация отсутствует"
            articles.append({"pmid": pmid, "title": title, "abstract": abstract})
        except Exception as e:
            continue
    return articles

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python pubmed_search.py 'ваш запрос'")
        sys.exit(1)
    
    query = sys.argv[1]
    results = search_pubmed(query)
    
    print(f"\n✅ Найдено {len(results)} статей:\n")
    for r in results:
        print(f"📄 PMID: {r['pmid']}")
        print(f"   {r['title']}")
        # Безопасное обрезание аннотации
        abstract_preview = (r['abstract'] or "Аннотация отсутствует")[:200]
        print(f"   Аннотация: {abstract_preview}...")
        print("-" * 80)