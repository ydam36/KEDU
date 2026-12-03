"""python -m tools.import_corpora --data data"""
from pathlib import Path
import argparse
import hashlib
import json
from kedu_coaching.importers import parse_m2, parse_l2k, parse_unlinked_kolla_scores, write_jsonl


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    raw, out = args.data / "raw", args.data / "normalized"
    out.mkdir(parents=True, exist_ok=True)
    kolla = parse_m2(raw / "kolla_m2")
    l2k = parse_l2k(raw / "l2k_jsonl", raw / "l2k_scores")
    scores = parse_unlinked_kolla_scores(list(raw.glob("kolla_v2_*.csv")))
    write_jsonl(out / "kolla_corrections.jsonl", kolla)
    write_jsonl(out / "l2k_essays.jsonl", l2k)
    write_jsonl(out / "kolla_scores_unlinked.jsonl", scores)
    report = {"kolla_correction_sentences": len(kolla), "l2k_essays": len(l2k),
              "l2k_scored": sum(x["scores"] is not None for x in l2k),
              "kolla_score_rows_unlinked": len(scores),
              "l2k_holdout": sum(x["split"] == "holdout" for x in l2k),
              "warnings": [
                  "KoLLA v2 CSV에는 원문·열 이름·글 ID가 없어 점수와 글을 임의로 연결하지 않았습니다. 공식 대응표 확인 전 글별 채점 검증에 사용하지 않습니다.",
                  "KoLLA M2에는 글/학습자 대응 ID가 없어 문장 사례 참조로만 사용합니다. 학습자별 분리 검증에는 새 자료 또는 검증된 대응표가 필요합니다.",
                  "L2K-ARG 쓰기 점수가 없는 글은 점수 0이 아니라 미평가 상태입니다.",
                  "L2K-ARG 원래 루브릭의 줄 수 기준은 문장 수와 다릅니다. 현재 과제에 자동 적용하지 않습니다.",
              ],
              "manifest": [{"file": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(raw.iterdir()) if p.is_file()]}
    (out / "import_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("manifest","warnings")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
