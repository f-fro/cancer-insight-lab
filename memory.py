import chromadb

class AgentMemory:
    def __init__(self, persist_directory="chroma_db"):
        # Используем ВСТРОЕННУЮ embedding-функцию ChromaDB (ONNX)
        self.client = chromadb.PersistentClient(path=persist_directory)
        self.collection = self.client.get_or_create_collection(
            name="hypotheses"
            # НЕТ явной embedding_function — используется встроенная по умолчанию
        )

    def add_hypothesis(self, entry_id: str, hypothesis: str, question: str, sources: list):
        self.collection.add(
            ids=[entry_id],
            documents=[hypothesis],
            metadatas=[{
                "question": question,
                "sources": ",".join(sources) if sources else "",
                "entry_id": entry_id
            }]
        )

    def search_similar(self, query: str, n_results=3):
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results
        )
        memories = []
        for i in range(len(results["ids"][0])):
            memories.append({
                "hypothesis": results["documents"][0][i],
                "question": results["metadatas"][0][i]["question"],
                "sources": results["metadatas"][0][i]["sources"].split(",") if results["metadatas"][0][i]["sources"] else [],
                "entry_id": results["metadatas"][0][i]["entry_id"]
            })
        return memories