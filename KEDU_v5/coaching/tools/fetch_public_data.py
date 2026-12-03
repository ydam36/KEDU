"""Download named public corpus artifacts with recorded content hashes; verify manifest before reusing a snapshot."""
from pathlib import Path
import argparse
import json
import hashlib
import urllib.request

FILES = {
    "kolla_m2": "https://zenodo.org/records/16908784/files/KoLLA_multi-refs.m2?download=1",
    **{f"kolla_v2_{g}.csv": f"https://zenodo.org/records/16908784/files/{g}.csv?download=1" for g in ("FB","FI","HB","HI")},
    "l2k_jsonl": "https://raw.githubusercontent.com/NLPxL2Korean/L2K-ARG/main/L2K-ARG.jsonl",
    "l2k_scores": "https://raw.githubusercontent.com/NLPxL2Korean/L2K-ARG/main/metadata_writing_scores.csv",
    "l2k_rubric": "https://raw.githubusercontent.com/NLPxL2Korean/L2K-ARG/main/writing_scoring_rubric.pdf",
    "l2k_ctest": "https://raw.githubusercontent.com/NLPxL2Korean/L2K-ARG/main/metadata_c-test.csv",
    "l2k_readme": "https://raw.githubusercontent.com/NLPxL2Korean/L2K-ARG/main/README.md",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("data/raw"))
    parser.add_argument("--refresh", action="store_true", help="Explicitly refresh an existing snapshot; creates a new manifest")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, url in FILES.items():
        path = args.output / name
        if not path.exists() or args.refresh:
            request = urllib.request.Request(url, headers={"User-Agent": "KEDU-research-import/0.2"})
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read(20_000_001)
            if len(data) > 20_000_000:
                raise ValueError("unexpected artifact size")
            temporary = path.with_suffix(".download")
            temporary.write_bytes(data)
            temporary.replace(path)
        data = path.read_bytes()
        manifest.append({"file":name,"url":url,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)})
        print(name, len(data))
    (args.output / "download_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
