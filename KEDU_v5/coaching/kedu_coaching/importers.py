"""Lossless, source-aware imports. Missing essay/score mappings are NEVER guessed."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import csv
import io
import hashlib
import json
import re


def digest(text: str):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalized_text(text: str):
    return re.sub(r"\s+", "", text)


def parse_m2(path: Path):
    records = []
    for number, block in enumerate(re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()), 1):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("S "):
            continue
        original = lines[0][2:]
        tokens = original.split()
        edits = defaultdict(list)
        for line in lines[1:]:
            if not line.startswith("A "):
                continue
            parts = line[2:].split("|||")
            if len(parts) < 6:
                raise ValueError(f"invalid M2 annotation at block {number}")
            start, end = map(int, parts[0].split())
            annotator = parts[5].strip()
            edits[annotator]  # Retain annotators whose correction is identical to source.
            if parts[1] == "noop" or start == -1:
                continue
            if not 0 <= start <= end <= len(tokens):
                raise ValueError(f"invalid M2 span at block {number}")
            edits[annotator].append({"start_token": start, "end_token": end, "error_code": parts[1], "replacement": "" if parts[2] == "-NONE-" else parts[2]})
        references = []
        for annotator, changes in edits.items():
            ordered = sorted(changes, key=lambda x: (x["start_token"], x["end_token"]), reverse=True)
            corrected = tokens[:]
            previous_start = len(tokens) + 1
            for change in ordered:
                if change["end_token"] > previous_start:
                    raise ValueError(f"overlapping edits at block {number}")
                corrected[change["start_token"]:change["end_token"]] = change["replacement"].split()
                previous_start = change["start_token"]
            references.append({"annotator_id": annotator, "text": " ".join(corrected), "edits": changes})
        records.append({
            "id": f"kolla-m2-{number:05d}", "dataset": "kolla", "record_type": "correction_pair",
            "source_text": original, "references": references, "text_hash": digest(normalized_text(original)),
            "essay_id": None, "participant_id": None, "genre": "unknown", "level": None,
            "split": "reference_only", "evaluation_eligible": False,
            "mapping_status": "sentence_to_essay_unavailable", "review_status": "corpus_human_annotation",
            "source_url": "https://zenodo.org/records/16908784", "source_locator": f"KoLLA_multi-refs.m2 block {number}",
        })
    return records


def parse_unlinked_kolla_scores(paths: list[Path]):
    result = []
    for path in sorted(paths):
        rows = [r for r in csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"))) if r]
        if not rows or rows[0][0] == "Timestamp":
            raise ValueError("Use the v2 headerless scores; v1 header alignment must be handled separately.")
        for row in rows:
            if len(row) < 12 or (len(row) - 2) % 10:
                raise ValueError(f"unexpected score layout: {path.name}")
            values = [float(x) for x in row[2:]]
            if any(x not in (0, 1, 2, 3) for x in values):
                raise ValueError("KoLLA scores must be 0..3")
            result.append({"dataset": "kolla", "source_file": path.name, "annotator_id": row[1],
                           "source_timestamp": row[0], "raw_values": values, "criterion_order": None,
                           "essay_ids": None, "mapping_status": "requires_verified_column_map",
                           "evaluation_eligible": False})
    return result


def participant_split(participant_id: str):
    # Same learner remains in the same partition across all topics. Stable across imports.
    return "holdout" if int(digest("kedu-split-v1:" + participant_id)[:8], 16) % 5 == 0 else "reference"


def parse_l2k(jsonl: Path, scores: Path):
    score_rows = {}
    for row in csv.DictReader(io.StringIO(scores.read_text(encoding="utf-8-sig"))):
        row = {k.strip(): v.strip() for k, v in row.items()}
        key = row.pop("id")
        if key in score_rows:
            raise ValueError("duplicate writing score ID")
        numeric = {k: float(v) if v else None for k, v in row.items()}
        dimensions = [numeric.get(x) for x in ["content and task fulfillment", "structure and essay development", "language use"]]
        if any(x is not None and not 0 <= x <= 10 for x in dimensions):
            raise ValueError(f"invalid L2K writing scores: {key}")
        if numeric.get("total") is not None and not 0 <= numeric["total"] <= 30:
            raise ValueError(f"invalid L2K total: {key}")
        score_rows[key] = numeric
    records, ids = [], set()
    for line in jsonl.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        rid = raw["id"]
        if rid in ids:
            raise ValueError("duplicate learner essay ID")
        ids.add(rid)
        match = re.fullmatch(r"ARG-([A-Z]+)_(\d+)(?:_(\d+))?", rid)
        if not match:
            raise ValueError(f"unrecognized learner ID: {rid}")
        group, participant, topic = match.groups()
        # Some heritage rows omit the topic suffix; use explicit JSON metadata, not a guess.
        topic = topic if topic is not None else str(raw.get("topic", "unknown"))
        pid = f"L2K-{group}-{participant}"
        if group == "CHN":
            topics = {"1": "자연 보존과 개발 중 무엇이 더 중요한가?", "2": "경쟁과 협력 중 무엇을 선호하는가?"}
        else:
            topics = {"1": "아동의 조기 언어 교육은 필요한가?", "2": "역사를 배워야 하는가?", "3": "경쟁과 협력 중 무엇을 선호하는가?"}
        records.append({"id": rid, "dataset": "l2k_arg", "record_type": "scored_essay" if rid in score_rows else "learner_essay",
                        "participant_id": pid, "group": group, "topic_id": topic, "prompt": topics.get(topic, ""),
                        "prompt_note": "repository prompt translated to Korean for display", "genre": "argumentative",
                        "source_text": raw["text"], "text_hash": digest(normalized_text(raw["text"])),
                        "c_test": raw.get("c-test"), "scores": score_rows.get(rid), "rubric_id": "L2K_ARG_ORIGINAL",
                        "references": [], "split": participant_split(pid), "evaluation_eligible": rid in score_rows,
                        "source_url": "https://github.com/NLPxL2Korean/L2K-ARG", "source_locator": f"raw_txt/{rid}.txt",
                        "review_status": "corpus_score_available" if rid in score_rows else "unscored_learner_text"})
    orphan = set(score_rows) - ids
    if orphan:
        raise ValueError(f"score IDs without essays: {sorted(orphan)[:3]}")
    by_hash = defaultdict(list)
    for record in records:
        by_hash[record["text_hash"]].append(record)
    for group in by_hash.values():
        if len({r["split"] for r in group}) > 1:
            for record in group:
                record["split"] = "quarantine"
                record["evaluation_eligible"] = False
    return records


def write_jsonl(path: Path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in records), encoding="utf-8")
