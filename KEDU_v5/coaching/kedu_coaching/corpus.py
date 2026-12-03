from __future__ import annotations
from pathlib import Path
from collections import Counter
from difflib import SequenceMatcher
import json
import re
from .importers import normalized_text


def grams(text: str):
    value = normalized_text(text)
    return {value[i:i+2] for i in range(max(0, len(value)-1))}


class Corpus:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.records = []
        for name in ["kolla_corrections.jsonl", "l2k_essays.jsonl"]:
            path = data_dir / "normalized" / name
            if path.exists():
                self.records += [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.lookup = {r["id"]: r for r in self.records}
        self.reference = [r for r in self.records if r["split"] in ("reference", "reference_only")]
        self.features = {r["id"]: grams(r["source_text"]) for r in self.reference}
        path = data_dir / "reference" / "textbooks.json"
        self.textbooks = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def retrieve(self, text: str, genre: str, origin_id=None, participant_id=None, limit=5):
        # A reference essay must NEVER be represented as a correct model answer.
        feature = grams(text)
        nt = normalized_text(text)
        known = self.lookup.get(origin_id, {})
        participant_id = participant_id or known.get("participant_id")
        scores = []
        for record in self.reference:
            if record["id"] == origin_id or (participant_id and record.get("participant_id") == participant_id):
                continue
            if record["dataset"] == "l2k_arg" and genre != "argumentative":
                continue
            original = normalized_text(record["source_text"])
            if not original or original == nt or (len(original) > 12 and original in nt):
                continue
            other = self.features[record["id"]]
            similarity = len(feature & other) / max(1, len(feature | other))
            # Exclude near-copies as well, not merely exact hashes.
            if similarity > .65 and SequenceMatcher(None, nt, original, autojunk=False).ratio() > .80:
                continue
            if similarity >= .012:
                scores.append((similarity, record))
        # Keep both kinds when applicable rather than letting long essays displace corrections.
        selected = []
        for dataset, cap in [("kolla", 3), ("l2k_arg", 2)]:
            rows = sorted((x for x in scores if x[1]["dataset"] == dataset), key=lambda x: (-x[0], x[1]["id"]))
            selected.extend(r for _, r in rows[:cap])
        return selected[:limit]

    def textbook_context(self, text: str, preferred: list[str]):
        candidates = [x for x in self.textbooks if x["id"] in preferred]
        if candidates:
            return candidates[:5]
        feature = grams(text)
        ranked = sorted(self.textbooks, key=lambda r: -len(feature & grams(r["excerpt"] + " ".join(r.get("targets", [])))))
        return [x for x in ranked[:3] if len(feature & grams(x["excerpt"])) >= 2]

    def stats(self):
        groups = Counter(r["dataset"] for r in self.records)
        path = self.data_dir / "normalized" / "import_report.json"
        audit = json.loads(path.read_text()) if path.exists() else {}
        return {"datasets": dict(groups), "textbook_entries": len(self.textbooks),
                "l2k_scored": sum(r.get("scores") is not None for r in self.records if r["dataset"] == "l2k_arg"),
                "holdout_essays": sum(r["split"] == "holdout" for r in self.records),
                "warnings": audit.get("warnings", []), "manifest": audit.get("manifest", [])}
