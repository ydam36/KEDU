
from pathlib import Path

import chromadb
import os


# ==========================================
# 1. 기본 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = ROOT_DIR / "chroma_db"

COLLECTION_NAME = "concept_db"

MODEL_NAME = "BAAI/bge-m3"

DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")


# ==========================================
# 2. Concept Retriever
# ==========================================

class ConceptRetriever:

    def __init__(self):

        # 기존 ChromaDB 연결
        self.client = chromadb.PersistentClient(
            path=str(DB_PATH)
        )

        # 기존 Collection 불러오기
        self.collection = self.client.get_collection(
            name=COLLECTION_NAME,
            embedding_function=None
        )

        # Query 임베딩 모델 로딩
        self.model = None

        print("Concept Retriever initialized")
        print("Total documents:", self.collection.count())


    # ==========================================
    # 3. Metadata Filter 생성
    # ==========================================

    def build_filter(
        self,
        level=None,
        unit=None,
        concept_type=None
    ):

        conditions = []

        if level is not None:
            conditions.append({"level": str(level)})

        if unit is not None:
            conditions.append({"unit": int(unit)})

        if concept_type is not None:
            conditions.append({"type": concept_type})

        if len(conditions) == 0:
            return None

        if len(conditions) == 1:
            return conditions[0]

        return {"$and": conditions}


    # ==========================================
    # 4. Semantic Search
    # ==========================================

    def search(
        self,
        query,
        k=5,
        level=None,
        unit=None,
        concept_type=None
    ):

        # Query 임베딩
        if self.model is None:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(MODEL_NAME, device=DEVICE)
        query_embedding = self.model.encode(
            [query],
            normalize_embeddings=True
        ).tolist()

        # Metadata 조건 생성
        where = self.build_filter(
            level=level,
            unit=unit,
            concept_type=concept_type
        )

        # ChromaDB 유사도 검색
        results = self.collection.query(
            query_embeddings=query_embedding,
            n_results=k,
            where=where,
            include=[
                "documents",
                "metadatas",
                "distances"
            ]
        )

        # 검색 결과 구조화
        retrieved = []

        for i in range(len(results["ids"][0])):

            distance = results["distances"][0][i]

            retrieved.append({
                "id": results["ids"][0][i],
                "page_content": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": float(distance),
                "similarity": float(1 - distance)
            })

        return retrieved


    # ==========================================
    # 5. Metadata 기반 전체 조회
    # ==========================================

    def get_by_metadata(
        self,
        level=None,
        unit=None,
        concept_type=None
    ):

        where = self.build_filter(
            level=level,
            unit=unit,
            concept_type=concept_type
        )

        results = self.collection.get(
            where=where,
            include=[
                "documents",
                "metadatas"
            ]
        )

        retrieved = []

        for i in range(len(results["ids"])):

            retrieved.append({
                "id": results["ids"][i],
                "page_content": results["documents"][i],
                "metadata": results["metadatas"][i]
            })

        return retrieved
