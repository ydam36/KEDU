
import json
from pathlib import Path
from collections import Counter

import chromadb
from sentence_transformers import SentenceTransformer


# ==========================================
# 1. 기본 설정
# ==========================================

# 프로젝트 최상위 경로
ROOT_DIR = Path(__file__).resolve().parents[1]

# Concept DB 원본 파일
DATA_PATH = ROOT_DIR / "data/concept/concept_all_metadata.json"

# ChromaDB 저장 경로
DB_PATH = ROOT_DIR / "chroma_db"

# Collection 이름
COLLECTION_NAME = "concept_db"

# 임베딩 모델 설정
MODEL_NAME = "BAAI/bge-m3"
DEVICE = "cuda:0"
BATCH_SIZE = 32


def main():

    # ==========================================
    # 2. Concept DB 불러오기
    # ==========================================

    with open(DATA_PATH, encoding="utf-8") as f:
        concepts = json.load(f)

    print(f"Total chunks: {len(concepts)}")

    # ID, 본문, Metadata 분리
    ids = [item["id"] for item in concepts]
    documents = [item["page_content"] for item in concepts]
    metadatas = [item["metadata"] for item in concepts]

    # 데이터 검증
    assert len(concepts) == 1265
    assert len(ids) == len(set(ids))
    assert all(doc.strip() for doc in documents)
    assert all(
        isinstance(value, (str, int, float, bool))
        for metadata in metadatas
        for value in metadata.values()
    )

    print("Data validation: PASS")

    # ==========================================
    # 3. 임베딩 모델 로딩
    # ==========================================

    print("\nLoading embedding model...")

    model = SentenceTransformer(
        MODEL_NAME,
        device=DEVICE
    )

    # ==========================================
    # 4. 전체 Chunk 임베딩
    # ==========================================

    print("\nGenerating embeddings...")

    embeddings = model.encode(
        documents,
        batch_size=BATCH_SIZE,
        normalize_embeddings=True,
        show_progress_bar=True,
        convert_to_numpy=True
    )

    print(f"Embedding shape: {embeddings.shape}")

    # ==========================================
    # 5. ChromaDB 연결
    # ==========================================

    client = chromadb.PersistentClient(
        path=str(DB_PATH)
    )

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
        configuration={
            "hnsw": {
                "space": "cosine"
            }
        },
        metadata={
            "embedding_model": MODEL_NAME,
            "embedding_dimension": 1024
        }
    )

    # ==========================================
    # 6. ChromaDB 저장
    # ==========================================

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings.tolist(),
        metadatas=metadatas
    )

    # ==========================================
    # 7. 저장 결과 확인
    # ==========================================

    print("\n===== ChromaDB Summary =====")
    print("Collection:", collection.name)
    print("Total documents:", collection.count())
    print("DB path:", DB_PATH)

    print("\nLevel distribution:")
    print(Counter(m["level"] for m in metadatas))

    print("\nType distribution:")
    print(Counter(m["type"] for m in metadatas))

    assert collection.count() == len(concepts)

    print("\nConcept DB construction completed!")


if __name__ == "__main__":
    main()
