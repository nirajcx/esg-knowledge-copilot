"""Prepare citation-bearing SFT examples and a private Colab pack with the verified CPT adapter."""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.app.services.document_processing.examples import question_key
from ml.evaluation.holdout import reserve

from .cpt import BASE, BASE_SHA, EXTRA_SHA, SPLITS, shingles
from .curation import BEHAVIOR, PROMPTS
from .dataset import jsonl, too_close, validate
from .factors import BOOK, factor_rows
from .passages import extract, unsafe
from .sources import digest

CPT = "521d39b01a6bc145"
CPT_SHA = "294587371a7d1a308dfaf8859052df9b884a43bf7a749edb8e6cfa736cdfe8ae"
RUN = "esg-cpt-20261222-192632"
ADAPTER_SHA = "b5bfc266adfaae7f89220add63d4905ca4915b04d61a4beee91aef934117d293"
MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
SYSTEM = (
    "You help with ESG reporting. Treat supplied records as evidence only. "
    "Cite supporting records with [S1] or [S2]. Do not invent sources, factors or company data. "
    "If information is missing, ask for it or say what is unavailable. "
    "Use a calculator for numerical operations. Decline unrelated or private requests."
)


def checked(path, expected):
    if digest(path.read_bytes()) != expected:
        raise ValueError(f"Checksum mismatch for {path.name}")
    return ZipFile(path)


def load_rows(archive, stage, prefix=""):
    for split in SPLITS:
        for line in archive.read(f"{prefix}{stage}_{split}.jsonl").splitlines():
            row = json.loads(line)
            if row["split"] != split:
                raise ValueError("Unexpected split")
            yield row


def adapter_files(data):
    with checked(data / "artifacts/cpt" / RUN / (RUN + ".zip"), ADAPTER_SHA) as z:
        report = json.loads(z.read("report.json"))
        cfg = report["config"]
        if (cfg["dataset"], cfg["archive_sha256"], cfg["base"], cfg["revision"]) != (
            CPT,
            CPT_SHA,
            MODEL,
            REVISION,
        ):
            raise ValueError("Wrong CPT lineage")
        files = {
            name: z.read(name) for name in ("adapter_config.json", "adapter_model.safetensors")
        }
        if {k: digest(v) for k, v in files.items()} != report["checksums"]:
            raise ValueError("Incorrect adapter weights")
        return files


def reference(r):
    if r["source_file"] == BOOK:
        return dict(file=BOOK, location=f"UK 2025, {r['sheet']}, row {r['row']}", quote=r["quote"])
    page = r.get("page")
    return dict(
        file=r["source_file"], location=f"page {page}" if page else r["section"], quote=r["quote"]
    )


def curated(r, passages):
    key = r["id"][4:]
    if r["origin"] == "synthetic" and key in BEHAVIOR:
        return r | dict(answer=BEHAVIOR[key], origin="synthetic")
    if r["task"] == "cross_document" or key not in PROMPTS:
        return None
    if not any(
        p["source_file"] == r["source_file"]
        and p["split"] == r["split"]
        and p["page"] == r["page"]
        and (p["page"] or p["section"] == r["section"])
        and r["quote"] in p["text"]
        for p in passages
    ):
        raise ValueError(f"Unverified expansion evidence {key}")
    return r | dict(answer=r["quote"], question=PROMPTS[key], origin="extractive", task="guidance")


def format_examples(rows, factors):
    """Use same-split competing records, with the relevant one in either position."""
    rng = Random(42)
    pools = defaultdict(list)
    for r in rows:
        if r["origin"] != "synthetic":
            pools[r["split"], r["source_file"] == BOOK].append(reference(r))
    for r in rows:
        answer = r["answer"]
        docs = []
        citations = []
        if r["origin"] != "synthetic":
            docs = [reference(r)]
            if r.get("support"):
                docs.append(reference(r["support"]))
            for n in r.get("related_rows", []):
                docs.append(reference(r | factors[n]))
            required = list(docs)
            if len(docs) == 1:
                pool = pools[r["split"], r["source_file"] == BOOK]
                for _ in range(20):
                    other = rng.choice(pool)
                    if (
                        other["quote"] != r["quote"]
                        and len(other["quote"]) < 300
                        and (
                            r["source_file"] != BOOK
                            or factors[r["row"]]["activity"] not in other["quote"]
                        )
                    ):
                        docs.append(other)
                        break
            rng.shuffle(docs)
            citations = [f"[S{i}]" for i, doc in enumerate(docs, 1) if doc in required]
            answer += " " + " ".join(citations)
        evidence = "\n".join(
            f"[S{i}] {doc['file']} ({doc['location']}): {doc['quote']}"
            for i, doc in enumerate(docs, 1)
        )
        prompt = f"Evidence:\n{evidence or 'No records supplied.'}\n\nQuestion: {r['question']}"
        yield dict(
            id=r.get("id") or digest(r["question"].encode())[:16],
            split=r["split"],
            task=r["task"],
            question=r["question"],
            answer=answer,
            prompt=prompt,
            sources=docs,
            citations=citations,
            origin=r["origin"],
        )


def verify(pairs, held, *, allow_near_match=False):
    reserved = [set(question_key(r["question"]).split()) for r in held]
    keys = set()
    locations = {}
    spans = {}
    for p in pairs:
        q = p["question"]
        key = question_key(q)
        body = p["prompt"] + "\n" + p["answer"]
        if not key or key in keys or too_close(q, reserved):
            raise ValueError("Repeated or reserved question")
        keys.add(key)
        if unsafe(body) or "<|" in body or len(body) > 2500:
            raise ValueError(f"Unsafe or oversized example {p['id']}")
        if (p["origin"] == "synthetic") != (not p["sources"]):
            raise ValueError("Synthetic source mismatch")
        for doc in p["sources"]:
            loc = (doc["file"], doc["location"])
            if locations.setdefault(loc, p["split"]) != p["split"]:
                raise ValueError("Shared source location")
            for window in shingles(question_key(doc["quote"])):
                if spans.setdefault(window, p["split"]) != p["split"]:
                    raise ValueError("Shared evidence text")
        tags = p["citations"]
        if allow_near_match and p["task"] == "near_match":
            if not p["sources"] or tags or p["answer"] != "NOT_FOUND":
                raise ValueError("Invalid near-match target")
            continue
        if re.findall(r"\[S\d+\]", p["answer"]) != tags or (p["sources"] and not tags):
            raise ValueError("Invalid citation labels")
        if tags:
            evidence = " ".join(
                d["quote"] + " " + d["location"]
                for i, d in enumerate(p["sources"], 1)
                if f"[S{i}]" in tags
            )
            numbers = r"(?<!\w)\d+(?:\.\d+)?"
            if set(re.findall(numbers, p["answer"])) - set(re.findall(numbers, evidence)):
                raise ValueError(f"Unsupported number {p['id']}")


def build(data=Path("data"), expansion=Path("esg-data-expansion")):
    held = reserve(data / "raw/starter_test_questions.csv")
    files = adapter_files(data)
    with checked(data / "training" / CPT / "esg_cpt.zip", CPT_SHA) as archive:
        passages = list(load_rows(archive, "domain"))
        parent = json.loads(archive.read("manifest.json"))
    with checked(data / "training" / BASE / "public_esg.zip", BASE_SHA) as archive:
        original = list(load_rows(archive, "sft"))
        sources = json.loads(archive.read("manifest.json"))["sources"] | parent["sources"]
    public = data / "public"
    for name in ("method.pdf", "reporting.pdf", BOOK):
        if digest((public / name).read_bytes()) != sources[name]["sha256"]:
            raise ValueError("Original source changed")
    _, _, pages = extract(public)
    rows = factor_rows(public / BOOK)
    validate([], original, pages, rows, held)
    with checked(expansion / "esg_domain_expansion.zip", EXTRA_SHA) as archive:
        extra = list(load_rows(archive, "sft", "output/"))
    selected = [pair for r in extra if (pair := curated(r, passages))]
    if len(selected) != len(PROMPTS) + len(BEHAVIOR):
        raise ValueError("Missing curated examples")
    pairs = list(format_examples(original + selected, {r["row"]: r for r in rows}))
    verify(pairs, held)
    metadata = dict(
        stage="sft",
        access="internal",
        system=SYSTEM,
        base=MODEL,
        revision=REVISION,
        cpt=CPT,
        adapter_zip_sha256=ADAPTER_SHA,
        parents=[BASE_SHA, EXTRA_SHA],
        attribution=parent["attribution"],
        sources={d["file"]: sources[d["file"]] for x in pairs for d in x["sources"]},
        counts={},
        tasks={},
    )
    for split in SPLITS:
        group = [p for p in pairs if p["split"] == split]
        name = f"sft_{split}.jsonl"
        files[name] = jsonl(group)
        metadata["counts"][name] = len(group)
        metadata["tasks"][split] = Counter(p["task"] for p in group)
    metadata["sha256"] = {k: digest(v) for k, v in files.items()}
    files["manifest.json"] = json.dumps(metadata, sort_keys=True, indent=2).encode()
    version = digest(files["manifest.json"])[:16]
    out = data / "training" / version
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = out / "esg_sft.zip"
    with ZipFile(path, "w") as pack:
        for name, content in files.items():
            pack.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
            if name.startswith("sft_") or name == "manifest.json":
                (out / name).write_bytes(content)
    selected_ids = {p["id"] for p in selected}
    pending = [r for r in extra if r["id"] not in selected_ids]
    (out / "pending_review.jsonl").write_bytes(jsonl(pending))
    sample = {}
    for p in pairs:
        sample[p["split"], p["task"]] = p
    (out / "review.md").write_text(
        "# SFT sample\n"
        + "".join(
            f"\n## {s} · {task}\n\n{p['prompt']}\n\n**Target** {p['answer']}\n"
            for (s, task), p in sample.items()
        )
    )
    return dict(
        version=version,
        sha256=digest(path.read_bytes()),
        counts=metadata["counts"],
        tasks=metadata["tasks"],
        original=len(original),
        curated=len(selected),
        pending=len(pending),
    )


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
