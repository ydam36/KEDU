"""Import the combined metadata once; keep raw user DB files unchanged."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil


def import_textbooks(source: Path, data: Path):
    records = json.loads(source.read_text(encoding="utf-8"))
    seen, normalized = set(), []
    for r in records:
        if r["id"] in seen:
            raise ValueError("Duplicate concept ID: " + r["id"])
        seen.add(r["id"])
        m = r["metadata"]
        normalized.append({
            "id": r["id"], "kind": "textbook",
            "title": "바로 배워 바로 쓰는 세종학당 한국어 " + str(m["level"]),
            "url": None, "locator": f'{m["unit"]}단원 · {m["concept"]} · 교재 쪽수 미제공',
            "content_verified": False, "teacher_reviewed": False,
            "verification_note": "사용자가 제공한 개념 DB의 내용입니다. 인쇄 교재 원문과 쪽수는 대조하지 않았습니다. 연결된 예문과 AI의 설명은 구분해서 확인하세요.",
            "excerpt": r["page_content"], "targets": [m["concept"]],
            "book_id": "KSIF_" + str(m["level"]), "level": str(m["level"]),
            "unit": m["unit"], "concept_type": m["type"], "source_file": m["source"],
            "printed_pages": [], "pdf_pages": [], "source_pdf_url": None,
        })
    target=data/"reference";target.mkdir(parents=True, exist_ok=True)
    (target/"textbooks.json").write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    raw=data/"raw"/"textbooks";raw.mkdir(parents=True, exist_ok=True)
    if source.resolve() != (raw/source.name).resolve():
        shutil.copy2(source,raw/source.name)
    audit={"count":len(normalized), "by_level":dict(Counter(r["level"] for r in normalized)),
           "by_type":dict(Counter(r["concept_type"] for r in normalized)), "source":source.name,
           "sha256":hashlib.sha256(source.read_bytes()).hexdigest(), "deduplication":"combined metadata only; do not append per-book files"}
    (target/"import_report.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding="utf-8")
    return normalized, audit


if __name__ == "__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("--data",type=Path,default=Path("data"));a=p.parse_args()
    _,audit=import_textbooks(a.source,a.data);print(json.dumps(audit,ensure_ascii=False,indent=2))
