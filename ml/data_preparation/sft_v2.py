"""Build an internal SFT v2 candidate offline. No model loading or training."""

import io
import json
import re
from collections import Counter
from pathlib import Path
from random import Random
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.app.services.document_processing.examples import question_key
from backend.app.services.evidence import _split_source_sentences, verify_grounded_draft
from ml.inference import assets
from ml.inference.local import messages
from ml.inference.retrieval import Source

from .dataset import jsonl, too_close
from .factors import factor_label
from .sft import CPT, CPT_SHA, SPLITS, SYSTEM, adapter_files, checked, load_rows, reference, verify
from .sft_v2_prompts import CROSS, EXTRA
from .sources import digest

V1 = "d747c663e6f7dcf0"
V1_SHA = "e2ebef6e9392e3a7199f58cd8aa50d73e6ebf8f0100b9a66d57d4af594dac872"
RESERVATIONS = (
    "0828c599c505cbe1b57378086d34a151b7f1dd02b001c7a502c7d5d6ff1f8069",
    "e49182f22abef1ca468db68280f614a2c6512631312a7d4048e39c0d0e3e90c6",
    "9d846c67dc26f8444b45296f485a2899a9da48ff060cd415f2e83c1ac648e58b",
)


def reserved(data, private):
    paths = [
        data / "evaluation/heldout.jsonl",
        private / "challenge-20261223/cases.jsonl",
        private / "sft-v2-reserved/cases.jsonl",
    ]
    held = []
    for path, pin in zip(paths, RESERVATIONS, strict=True):
        raw = path.read_bytes()
        if digest(raw) != pin:
            raise ValueError("Reserved evaluation file changed")
        held.extend({"question": json.loads(line)["question"]} for line in raw.splitlines())
    return held


def support(row):
    (tag,) = row["citations"]
    return row["sources"][int(tag[2]) - 1]


def prose(split, task, question, docs, indices):
    if task == "cross_document" and (
        len({d["file"] for d in docs}) != 2 or sorted(indices) != [0, 1]
    ):
        raise ValueError("Expected two different documents")
    lines = [
        f"{sentence} [S{i + 1}]"
        for i in indices
        for sentence in _split_source_sentences(docs[i]["quote"])
    ]
    answer = "\n".join(lines) if lines else "NOT_FOUND"
    records = [Source("record", str(i), d["quote"]) for i, d in enumerate(docs, 1)]
    return dict(
        id=digest(question.encode())[:16],
        split=split,
        task=task,
        question=question,
        prompt=messages(question, records, format_cue=False)[1]["content"],
        answer=answer,
        sources=docs,
        citations=re.findall(r"\[S\d+\]", answer),
        origin="extractive",
    )


def workbook(row):
    fields = support(row)["quote"].split(" | ")
    unit, output, value = fields[-3:]
    if output != "kg CO2e":
        raise ValueError("Unexpected output unit")
    target = (
        factor_label(dict(unit=unit, value=value)) + "."
        if row["task"] == "lookup"
        else f"The table assigns {fields[1]}."
    )
    if row["answer"] != target + " " + row["citations"][0]:
        raise ValueError("Workbook target differs from cited row")
    return row


def candidates(originals, passages):
    validation = [
        set(question_key(r["question"]).split()) for r in originals if r["split"] == "validation"
    ]
    for split in SPLITS:
        group = [r for r in originals if r["split"] == split]
        for r in group:
            if r["origin"] == "synthetic":
                yield r
        for task in ("lookup", "scope"):
            pool = [r for r in group if r["task"] == task]
            if split == "train":
                pool = [r for r in pool if not too_close(r["question"], validation)]
            for r in Random(42).sample(pool, 30 if split == "train" else 4):
                yield workbook(r)
        guidance = [r for r in group if r["task"] == "guidance"]
        for r in guidance:
            yield prose(
                split, "guidance", r["question"], r["sources"], [r["sources"].index(support(r))]
            )
        for n, (a, b) in enumerate(CROSS[split]):
            left, right = guidance[a], guidance[b]
            docs = [support(left), support(right)]
            order = [0, 1] if n % 2 else [1, 0]
            yield prose(
                split,
                "cross_document",
                left["question"] + " " + right["question"],
                [docs[i] for i in order],
                order,
            )
        extras = []
        for (i, j), (positive, negative) in EXTRA.items():
            p = passages[i]
            if p["split"] == split:
                quote = _split_source_sentences(p["text"])[j]
                extras.append((reference(p | {"quote": quote}), positive, negative))
        # Keep identical evidence for positive and negative pairs, including distractors.
        for n, (doc, positive, negative) in enumerate(extras):
            docs = [doc]
            if n % 2:
                docs.append(extras[n - 1][0])
                if n % 4 == 3:
                    docs.reverse()
            yield prose(split, "guidance", positive, docs, [docs.index(doc)])
            yield prose(split, "near_match", negative, docs, [])


def tokenizer():
    from transformers import AutoTokenizer

    for name in (
        "tokenizer.json",
        "tokenizer_config.json",
        "vocab.json",
        "merges.txt",
        "config.json",
    ):
        assets.verify(assets.BASE / name, assets.MODEL_FILES[name])
    return AutoTokenizer.from_pretrained(assets.BASE, local_files_only=True)


def select(rows, tok):
    kept = []
    removed = Counter()
    lengths = []
    for row in rows:
        if row["task"] in ("guidance", "cross_document"):
            result = verify_grounded_draft(row["answer"], [d["quote"] for d in row["sources"]])
            if not result.accepted:
                removed[result.reason] += 1
                continue
        chat = [dict(role="system", content=SYSTEM), dict(role="user", content=row["prompt"])]
        prefix = tok.apply_chat_template(
            chat, tokenize=True, return_dict=False, add_generation_prompt=True
        )
        size = len(tok.encode(row["answer"], add_special_tokens=False)) + 1
        total = len(prefix) + size
        if size > 128 or total > 768:
            removed[row["task"] + "_length"] += 1
            continue
        lengths.append((size, total))
        kept.append(row)
    Random(42).shuffle(kept)
    return kept, dict(
        excluded=removed,
        max_target=max(x for x, _ in lengths),
        max_total=max(y for _, y in lengths),
    )


def notebook(version, sha):
    path = Path(__file__).parents[1] / "notebooks/03_supervised_finetuning.ipynb"
    nb = json.loads(path.read_bytes())
    replacements = {
        "**Stage B**": "**Stage B v2**",
        "The pack is heavily weighted toward UK factor lookup and selection.": "Use sentence-level citations for prose and NOT_FOUND for near matches without the requested detail.",
        "one epoch takes 260 optimizer updates.": "the notebook calculates the update count from the verified split.",
        "Expect 2,077 training examples and 247 validation examples.": "Check the counts against the local v2 audit.",
        V1: version,
        V1_SHA: sha,
        "03-sft-v1": "03-sft-v2",
        '("guidance" if row["task"] == "guidance" else "workbook")': 'row["task"]',
        '"esg-sft-"': '"esg-sft-v2-"',
    }
    for cell in nb["cells"]:
        source = "".join(cell["source"])
        for old, new in replacements.items():
            source = source.replace(old, new)
        if cell["cell_type"] == "code":
            compile(source, str(path), "exec")
        cell["source"] = source.splitlines(keepends=True)
    return json.dumps(nb, indent=1).encode()


def review_sheet(rows):
    sections = [
        "# Private SFT v2 review",
        "Check relevance, completeness, units and citations. For NOT_FOUND, verify that every supplied record lacks the requested detail. Record decisions separately.",
    ]
    for r in sorted(rows, key=lambda x: (x["task"], x["split"], x["id"])):
        refs = [f"- S{i} — {d['file']} · {d['location']}" for i, d in enumerate(r["sources"], 1)]
        sections.extend(
            [
                f"## {r['task']} · {r['split']} · {r['id']}",
                *refs,
                f"```text\n{r['prompt']}\n\nTarget\n{r['answer']}\n```",
            ]
        )
    return "\n\n".join(sections).encode()


def build(data=Path("data"), private=None):
    held = reserved(data, private or Path.home() / ".esg-private-eval")
    root = data / "training"
    with checked(root / V1 / "esg_sft.zip", V1_SHA) as z:
        meta = json.loads(z.read("manifest.json"))
        originals = list(load_rows(z, "sft"))
    with checked(root / CPT / "esg_cpt.zip", CPT_SHA) as z:
        parent = json.loads(z.read("manifest.json"))
        passages = list(load_rows(z, "domain"))
    files = adapter_files(data)
    rows, audit = select(candidates(originals, passages), tokenizer())
    verify(rows, held, allow_near_match=True)
    train_keys = [set(question_key(r["question"]).split()) for r in rows if r["split"] == "train"]
    if any(too_close(r["question"], train_keys) for r in rows if r["split"] == "validation"):
        raise ValueError("Similar questions across splits")
    sources = parent["sources"] | meta["sources"]
    meta.update(
        recipe="sft-v2",
        parents=[V1_SHA, CPT_SHA],
        reservations=RESERVATIONS,
        sources={d["file"]: sources[d["file"]] for r in rows for d in r["sources"]},
    )
    for split in SPLITS:
        group = [r for r in rows if r["split"] == split]
        name = f"sft_{split}.jsonl"
        files[name] = jsonl(group)
        meta["counts"][name] = len(group)
        meta["tasks"][split] = Counter(r["task"] for r in group)
    meta["sha256"] = {k: digest(v) for k, v in files.items()}
    files["manifest.json"] = json.dumps(meta, sort_keys=True, indent=2).encode()
    version = digest(files["manifest.json"])[:16]
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as pack:
        for name, content in files.items():
            pack.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    raw = buffer.getvalue()
    sha = digest(raw)
    audit.update(
        version=version, sha256=sha, counts=meta["counts"], tasks=meta["tasks"], reserved=len(held)
    )
    out = root / version
    out.mkdir(mode=0o700, exist_ok=True)
    outputs = {k: v for k, v in files.items() if not k.startswith("adapter")}
    outputs.update(
        {
            "review.md": review_sheet(rows),
            "esg_sft.zip": raw,
            "03_sft_v2.ipynb": notebook(version, sha),
            "audit.json": json.dumps(audit, indent=2).encode(),
        }
    )
    for name, content in outputs.items():
        path = out / name
        if path.exists() and path.read_bytes() == content:
            continue
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(content)
    return audit


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
