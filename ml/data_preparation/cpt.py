"""Build an internal Stage A archive using two locally verified inputs."""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.app.services.document_processing.examples import question_key
from ml.evaluation.holdout import reserve

from .dataset import jsonl
from .passages import unsafe
from .sources import LICENSE, digest

BASE = "c4a7cc125bab0cfc"
BASE_SHA = "15c44d68dc6803b34c982477ffdaeba0fe8898b2bc13781031b0063c2733e803"
EXTRA_SHA = "340c8674e827b2f40a35584c7e85f79dd4ef379c5c848126c5cfc60330aa6393"
SPLITS = ("train", "validation")
NOISE = re.compile(
    r"@|https?://|www\.|\.{3}|_{2}|\ufffd|[\ue000-\uf8ff]|[\u0900-\u097f]|"
    r"official journal|\bOJ [LC]\b|\bOJ L,|page \d+ of \d+|\bELI:|"
    r":\d+ \d+ |Non-exhaustive list of factors to consider in Materiality Assessment|GHG Inventory Guidance|table of contents|copyright|all rights reserved|"
    r"\b(?:click here|enter the data|select the|drop.down menu|page intentionally blank)\b|"
    r"\b(?:FY|F.Y.) (?:current|previous)|\b(?:yes/no|y/n)\b|\b(?:Tel|Fax):",
    re.I,
)
# These sources consist primarily of tabular factors and blank reporting templates.
TABLES = {
    "us_epa_ghg_hub_pdf",
    "in_sebi_brsr_format_2021",
    "in_sebi_brsr_updated_2023",
    "in_sebi_brsr_core_annexure1_2023",
}


def clean(text):
    """Keep one contiguous run of prose. Never splice unrelated fragments together."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if unsafe(text) or "@" in text:
        return ""
    runs = [""]
    for sentence in re.split(r"(?<=[.!?]) (?=[A-Z(0-9])", text):
        words = sentence.split()
        if (
            NOISE.search(sentence)
            or len(words) < 6
            or not sentence.endswith((".", "?", "!"))
            or sentence.endswith((" p.", " Art.", " e.g.", " i.e.", " No."))
            or sentence.count("(") != sentence.count(")")
            or sum(c.isalpha() for c in sentence) < 0.62 * len(sentence)
            or not re.match(r"^(?:[A-Z]|\([a-z0-9]{1,4}\) [A-Za-z])", sentence)
            or re.search(r"\b(?:[A-Z]{3,} ){5}|\d{1,3}/\d{2,3} EN\b", sentence)
        ):
            if runs[-1]:
                runs.append("")
        else:
            runs[-1] += " " + sentence
    best = max(runs, key=len).strip()
    return best if len(best.split()) >= 25 else ""


def shingles(key):
    tokens = key.split()
    return {" ".join(tokens[i : i + 20]) for i in range(len(tokens) - 19)}


def inputs(data, expansion):
    sources = {}
    rows = []
    for extra, path, expected in [
        (False, data / "training" / BASE / "public_esg.zip", BASE_SHA),
        (True, expansion / "esg_domain_expansion.zip", EXTRA_SHA),
    ]:
        if digest(path.read_bytes()) != expected:
            raise ValueError(f"Unexpected parent archive {path.name}")
        with ZipFile(path) as archive:
            prefix = "output/" if extra else ""
            meta = json.loads(
                archive.read(prefix + ("source_manifest.json" if extra else "manifest.json"))
            )
            if extra:
                for src in meta["sources"]:
                    if src.get("sha256") and src["training_eligibility"] == "training_eligible":
                        sources[src["local_filename"]] = {
                            k: src[k]
                            for k in (
                                "source_id",
                                "document_name",
                                "attribution",
                                "publisher",
                                "version",
                                "official_url",
                                "download_url",
                                "sha256",
                                "license",
                                "license_url",
                                "jurisdiction",
                            )
                        }
            else:
                for name, src in meta["sources"].items():
                    if name.endswith(".pdf"):
                        sources[name] = {**src, "jurisdiction": "uk", "license_url": LICENSE}
            for split in SPLITS:
                for line in archive.read(prefix + f"domain_{split}.jsonl").splitlines():
                    row = json.loads(line)
                    source = sources[row["source_file"]]
                    if row["split"] != split or (extra and row["source_id"] != source["source_id"]):
                        raise ValueError("Incorrect source or partition")
                    rows.append(row)
    for name, src in sources.items():
        folder = expansion / "data/raw" if "source_id" in src else data / "public"
        if digest((folder / name).read_bytes()) != src["sha256"]:
            raise ValueError(f"Changed original source {name}")
    return rows, sources


def select(rows, questions):
    held = {question_key(q["question"]) for q in questions}
    kept = []
    excluded = {}
    seen = set()
    spans = set()
    locations = {}
    words = Counter()

    # Preserve validation evidence first. Apply the EU sampling budget to training only.
    def priority(r):
        return (r["split"] == "train", r.get("jurisdiction") == "eu", digest(r["text"].encode()))

    for r in sorted(rows, key=priority):
        name = r["source_file"]
        split = r["split"]
        region = r.get("jurisdiction", "uk")
        idx = r.get("id") or digest(r["text"].encode())[:16]
        text = clean(r["text"]) if "source_id" in r else r["text"]
        key = question_key(text)
        overlap = shingles(key)
        size = len(text.split())
        loc = r.get("page") or r.get("section")
        if r.get("source_id") in TABLES:
            reason = "table"
        elif not key or unsafe(text) or NOISE.search(text):
            reason = "noise_or_incomplete"
        elif any(q in key for q in held):
            reason = "reserved"
        elif not loc or locations.get((name, loc), split) != split:
            reason = "location"
        elif key in seen or not spans.isdisjoint(overlap):
            reason = "duplicate_or_shared_20_words"
        elif (
            split == "train"
            and region == "eu"
            and words["eu"] + size > 2 * (words.total() - words["eu"])
        ):
            reason = "eu_word_budget"
        else:
            seen.add(key)
            spans.update(overlap)
            locations[name, loc] = split
            if split == "train":
                words[region] += size
            row = dict(id=idx, source_file=name, split=split, text=text, page=r.get("page"))
            if not row["page"]:
                row["section"] = r["section"]
            kept.append(row)
            continue
        excluded[idx] = reason
    return kept, excluded, words


def build(data=Path("data"), expansion=Path("esg-data-expansion")):
    questions = reserve(data / "raw/starter_test_questions.csv")
    rows, sources = inputs(data, expansion)
    kept, excluded, words = select(rows, questions)
    used = {r["source_file"] for r in kept}
    by_split = {s: [r for r in kept if r["split"] == s] for s in SPLITS}
    if not all(by_split.values()) or len(kept) + len(excluded) != len(rows):
        raise ValueError("Missing split or duplicate input IDs")
    files = {f"domain_{s}.jsonl": jsonl(group) for s, group in by_split.items()}
    manifest = dict(
        stage="cpt",
        access="internal",
        parents=[BASE_SHA, EXTRA_SHA],
        sources={n: sources[n] for n in sorted(used)},
        attribution="Contains public sector information licensed under the Open Government Licence v3.0. Additional excerpts cleaned and shortened from the attributed sources. SEBI materials included under developer-confirmed internal permission. No public redistribution.",
        counts={f"domain_{s}.jsonl": len(group) for s, group in by_split.items()},
        sha256={n: digest(b) for n, b in files.items()},
    )
    files["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode()
    version = digest(files["manifest.json"])[:16]
    target = data / "training" / version
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = target / "esg_cpt.zip"
    with ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
            (target / name).write_bytes(content)
    report = dict(
        version=version,
        sha256=digest(path.read_bytes()),
        counts=manifest["counts"],
        train_words=words,
        exclusions=Counter(excluded.values()),
        source_count=len(used),
        heldout_count=len(questions),
        input_count=len(rows),
        by_source={s: Counter(r["source_file"] for r in group) for s, group in by_split.items()},
    )
    (target / "audit.json").write_text(json.dumps(report | {"excluded_ids": excluded}, indent=2))
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
