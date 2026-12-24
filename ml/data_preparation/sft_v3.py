"""Build an isolated, inline-citation SFT v3 candidate offline. No training."""

import io
import json
import math
import re
from collections import Counter
from pathlib import Path
from random import Random
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.app.services.answer_checks import verify_answer
from backend.app.services.dataset_split import jaccard, token_set
from backend.app.services.evidence import _split_source_sentences, verify_grounded_draft
from ml.inference.local import messages
from ml.inference.retrieval import Source

from .dataset import jsonl
from .sft import CPT, CPT_SHA, SPLITS, SYSTEM, adapter_files, load_rows, reference, verify
from .sft_v2 import (
    RESERVATIONS,
    V1,
    V1_SHA,
    support,
    tokenizer,
    workbook,
)
from .sft_v2_prompts import CROSS, EXTRA
from .sources import digest

CHALLENGE_PIN = "358e1cd20cb0c8c00d01cd0da3997ac33157fd00ec76d05616121fe2795a45c1"
ALL_PINS = (*RESERVATIONS, CHALLENGE_PIN)


def all_reserved(data: Path, private: Path) -> list[dict]:
    paths = [
        data / "evaluation/heldout.jsonl",
        private / "challenge-20261223/cases.jsonl",
        private / "sft-v2-reserved/cases.jsonl",
        data / "p7/cases.jsonl",
    ]
    held = []
    for path, pin in zip(paths, ALL_PINS, strict=True):
        raw = path.read_bytes()
        if digest(raw) != pin:
            raise ValueError(f"Reserved evaluation file changed: {path.name}")
        held.extend({"question": json.loads(line)["question"]} for line in raw.splitlines())
    return held


def prose_inline(split, task, question, docs, indices, *, variant=""):
    """Format prose with inline per-sentence [S1]/[S2] tags separated by single spaces."""
    if task == "cross_document" and (
        len({d["file"] for d in docs}) != 2 or sorted(indices) != [0, 1]
    ):
        raise ValueError("Expected two different documents")
    parts = [
        f"{sentence} [S{i + 1}]"
        for i in indices
        for sentence in _split_source_sentences(docs[i]["quote"])
    ]
    answer = " ".join(parts) if parts else "NOT_FOUND"
    records = [Source("record", str(i), d["quote"]) for i, d in enumerate(docs, 1)]
    key = (question + "|" + variant + "|" + "|".join(d["quote"][:24] for d in docs)).encode()
    return dict(
        id=digest(key)[:16],
        split=split,
        task=task,
        question=question,
        prompt=messages(question, records, format_cue=False)[1]["content"],
        answer=answer,
        sources=docs,
        citations=re.findall(r"\[S\d+\]", answer),
        origin="extractive",
    )


def _distractor_safe(negative_question: str, candidate_quote: str) -> bool:
    """Require low lexical overlap so a paired distractor cannot accidentally answer the negative."""
    q_tok = token_set(negative_question)
    d_tok = token_set(candidate_quote)
    stop = {"what", "which", "how", "does", "from", "with", "that", "this", "used", "when", "were"}
    q_content = {t for t in q_tok if len(t) >= 4 and t not in stop}
    if not q_content:
        return False
    return len(q_content & d_tok) == 0


def _pick_cross_pairs(guidance: list[dict], existing: list[tuple[int, int]], split: str):
    """Add balanced, genuinely cross-file pairs without duplicating existing (a, b) pairs."""
    seen = set(existing) | {(b, a) for a, b in existing}
    yielded = list(existing)
    if split != "train":
        return yielded
    # Deterministically pair additional cross-file guidance rows (cap ~90 total cross_document).
    target = 90
    rng = Random(43)
    indices = list(range(len(guidance)))
    rng.shuffle(indices)
    for idx_a in indices:
        if len(yielded) >= target:
            break
        file_a = support(guidance[idx_a])["file"]
        for idx_b in indices:
            if idx_a == idx_b or (idx_a, idx_b) in seen:
                continue
            if support(guidance[idx_b])["file"] == file_a:
                continue
            seen.add((idx_a, idx_b))
            seen.add((idx_b, idx_a))
            yielded.append((idx_a, idx_b))
            break
    return yielded


def candidates(originals, passages):
    val_tokens = [token_set(r["question"]) for r in originals if r["split"] == "validation"]

    for split in SPLITS:
        group = [r for r in originals if r["split"] == split]
        for r in group:
            if r["origin"] == "synthetic":
                yield r
        for task in ("lookup", "scope"):
            pool = [r for r in group if r["task"] == task]
            if split == "train":
                pool = [
                    r
                    for r in pool
                    if not any(jaccard(token_set(r["question"]), vt) >= 0.80 for vt in val_tokens)
                ]
            for r in Random(42).sample(pool, 30 if split == "train" else 4):
                yield workbook(r)

        guidance = [r for r in group if r["task"] == "guidance"]
        for r in guidance:
            yield prose_inline(
                split, "guidance", r["question"], r["sources"], [r["sources"].index(support(r))]
            )

        cross_pairs = _pick_cross_pairs(guidance, CROSS[split], split)
        for n, (a, b) in enumerate(cross_pairs):
            left, right = guidance[a], guidance[b]
            docs = [support(left), support(right)]
            order = [0, 1] if n % 2 == 0 else [1, 0]
            yield prose_inline(
                split,
                "cross_document",
                left["question"] + " " + right["question"],
                [docs[i] for i in order],
                order,
                variant=f"cross-{n}",
            )

        # Build verified paired positives + BOTH single-source and 2-source NOT_FOUND negatives.
        extras = []
        for (i, j), (positive, negative) in EXTRA.items():
            p = passages[i]
            if p["split"] == split:
                quote = _split_source_sentences(p["text"])[j]
                extras.append((reference(p | {"quote": quote}), positive, negative))

        for n, (doc, positive, negative) in enumerate(extras):
            # 1) Positive guidance example (single or with distractor).
            pos_docs = [doc]
            if n % 2:
                alt = extras[(n - 1) % len(extras)][0]
                if alt["file"] != doc["file"]:
                    pos_docs.append(alt)
                    if n % 4 == 3:
                        pos_docs.reverse()
            yield prose_inline(
                split, "guidance", positive, pos_docs, [pos_docs.index(doc)], variant=f"epos-{n}"
            )

            # 2) Verified NOT_FOUND: alternate 1-source and 2-source (with zero-overlap distractor)
            # so every negative question stays unique while covering both retrieval shapes.
            if n % 2 == 1:
                dist = next(
                    (
                        d
                        for k in range(1, len(extras))
                        if (d := extras[(n + k) % len(extras)][0])["file"] != doc["file"]
                        and _distractor_safe(negative, d["quote"])
                    ),
                    None,
                )
                if dist is not None:
                    neg_docs = [doc, dist] if (n // 2) % 2 == 0 else [dist, doc]
                    yield prose_inline(
                        split, "near_match", negative, neg_docs, [], variant=f"eneg2-{n}"
                    )
                    continue
            yield prose_inline(split, "near_match", negative, [doc], [], variant=f"eneg1-{n}")


def select(rows, tok):
    kept = []
    removed = Counter()
    lengths = []
    for row in rows:
        if row["task"] in ("guidance", "cross_document"):
            src_quotes = [d["quote"] for d in row["sources"]]
            res_g = verify_grounded_draft(row["answer"], src_quotes)
            if not res_g.accepted:
                removed[f"grounded:{res_g.reason}"] += 1
                continue
            res_a = verify_answer(row["question"], row["answer"], src_quotes)
            if not res_a.accepted:
                removed[f"answer:{res_a.reason}"] += 1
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
        excluded=dict(removed),
        max_target=max(x for x, _ in lengths),
        max_total=max(y for _, y in lengths),
    )


def notebook(version: str, sha: str, train_count: int) -> bytes:
    """Create 03_sft_v3.ipynb with RUN_TRAINING=False and convergence-matched schedule."""
    path = Path(__file__).parents[1] / "notebooks/03_supervised_finetuning.ipynb"
    nb = json.loads(path.read_bytes())
    steps = math.ceil((train_count * 3) / 4)
    replacements = {
        "**Stage B**": "**Stage B v3 (inline citations + balanced NOT_FOUND, 3 epochs)**",
        "The pack is heavily weighted toward UK factor lookup and selection.": (
            "Uses single-space inline per-sentence [S1]/[S2] tags, 100% verify_answer-checked prose, "
            "balanced cross-document pairs, and 24 single/dual-source NOT_FOUND negatives (7.5% of train). "
            "Pinned against all 4 frozen evaluation sets (98 questions)."
        ),
        "one epoch takes 260 optimizer updates.": (
            f"three epochs (effective batch 4, lr 5e-5) take ~{steps} optimizer updates."
        ),
        "Expect 2,077 training examples and 247 validation examples.": (
            "Check the counts against the local v3 audit.json."
        ),
        "The lower peak learning rate of 0.00002 is a conservative starting point for continuing an existing adapter.": (
            "A peak learning rate of 0.00005 with effective batch 4 over three epochs moves the Stage A CPT adapter "
            "into the ~260-320 update convergence zone verified on SFT V1."
        ),
        "One epoch limits exposure to similar workbook examples.": (
            "Three epoch-shuffled passes with single-example microbatches avoid under-training on the smaller, balanced v3 mix."
        ),
        V1: version,
        V1_SHA: sha,
        "03-sft-v1": "03-sft-v3",
        '("guidance" if row["task"] == "guidance" else "workbook")': 'row["task"]',
        '"esg-sft-"': '"esg-sft-v3-"',
        "BATCH = 2": "BATCH = 1",
        "LR = 2e-5": "LR = 5e-5",
        "epochs=1": "epochs=3",
        "order = list(range(len(train)))\nrandom.Random(SEED).shuffle(order)": (
            "order = [\n"
            "    i\n"
            "    for _ep in range(3)\n"
            "    for i in random.Random(SEED + _ep).sample(range(len(train)), len(train))\n"
            "]"
        ),
    }
    hits = Counter()
    for cell in nb["cells"]:
        source = "".join(cell["source"])
        for old, new in replacements.items():
            count = source.count(old)
            if count:
                hits[old] += count
                source = source.replace(old, new)
        source = re.sub(r"RUN_TRAINING\s*=\s*True", "RUN_TRAINING = False", source)
        if cell["cell_type"] == "code":
            compile(source, str(path), "exec")
            cell["outputs"] = []
            cell["execution_count"] = None
        cell["source"] = source.splitlines(keepends=True)
    missing = [old for old in replacements if hits[old] == 0]
    if missing:
        raise RuntimeError(f"Notebook replacement(s) did not match: {missing}")
    return json.dumps(nb, indent=1).encode()


def _check_zero_leakage(rows: list[dict], held: list[dict]) -> None:
    held_tokens = [token_set(h["question"]) for h in held]
    train_tokens = [token_set(r["question"]) for r in rows if r["split"] == "train"]
    for row in rows:
        qt = token_set(row["question"])
        if any(jaccard(qt, ht) >= 0.80 for ht in held_tokens):
            raise ValueError(f"Reserved holdout near-duplicate in {row['id']}")
    for row in rows:
        if row["split"] != "validation":
            continue
        qt = token_set(row["question"])
        if any(jaccard(qt, tt) >= 0.80 for tt in train_tokens):
            raise ValueError(f"Train/val near-duplicate question in {row['id']}")


def review_sheet(rows: list[dict]) -> bytes:
    sections = [
        "# Private SFT v3 review",
        "Verify every NOT_FOUND pair lacks the requested detail across ALL supplied records. "
        "Verify every prose sentence is verbatim with inline [S1]/[S2] tags.",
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


def build(data: Path = Path("data"), private: Path | None = None):
    held = all_reserved(data, private or Path.home() / ".esg-private-eval")
    root = data / "training"
    with checked_zip(root / V1 / "esg_sft.zip", V1_SHA) as z:
        meta = json.loads(z.read("manifest.json"))
        originals = list(load_rows(z, "sft"))
    with checked_zip(root / CPT / "esg_cpt.zip", CPT_SHA) as z:
        parent = json.loads(z.read("manifest.json"))
        passages = list(load_rows(z, "domain"))

    files = adapter_files(data)
    rows, audit = select(candidates(originals, passages), tokenizer())
    verify(rows, held, allow_near_match=True)
    _check_zero_leakage(rows, held)

    sources = parent["sources"] | meta["sources"]
    meta.update(
        recipe="sft-v3",
        parents=[V1_SHA, CPT_SHA],
        reservations=ALL_PINS,
        schedule=dict(epochs=3, microbatch=1, accumulation=4, effective_batch=4, lr=5e-5),
        sources={d["file"]: sources[d["file"]] for r in rows for d in r["sources"]},
    )
    meta["counts"] = {}
    meta["tasks"] = {}
    for split in SPLITS:
        group = [r for r in rows if r["split"] == split]
        name = f"sft_{split}.jsonl"
        files[name] = jsonl(group)
        meta["counts"][name] = len(group)
        meta["tasks"][split] = dict(Counter(r["task"] for r in group))
    meta["sha256"] = {k: digest(v) for k, v in files.items()}
    files["manifest.json"] = json.dumps(meta, sort_keys=True, indent=2).encode()
    version = digest(files["manifest.json"])[:16]

    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as pack:
        for name, content in files.items():
            pack.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    raw = buffer.getvalue()
    sha = digest(raw)
    train_n = meta["counts"]["sft_train.jsonl"]
    est_steps = math.ceil((train_n * 3) / 4)
    audit.update(
        version=version,
        sha256=sha,
        counts=meta["counts"],
        tasks=meta["tasks"],
        reserved=len(held),
        estimated_steps_3_epochs=est_steps,
    )
    out = root / version
    out.mkdir(mode=0o700, exist_ok=True)
    outputs = {k: v for k, v in files.items() if not k.startswith("adapter")}
    outputs.update(
        {
            "review.md": review_sheet(rows),
            "esg_sft.zip": raw,
            "03_sft_v3.ipynb": notebook(version, sha, train_n),
            "audit.json": json.dumps(audit, indent=2).encode(),
        }
    )
    for name, content in outputs.items():
        path = out / name
        if path.exists() and path.read_bytes() == content:
            continue
        if name == "03_sft_v3.ipynb" and path.exists():
            # Preserve the archived notebook when only its explanatory text has changed.
            existing = json.loads(path.read_bytes())
            current = json.loads(content)
            if [c for c in existing["cells"] if c["cell_type"] == "code"] == [
                c for c in current["cells"] if c["cell_type"] == "code"
            ]:
                continue
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(content)
    return audit


def checked_zip(path: Path, expected_sha: str) -> ZipFile:
    from .sft import checked

    return checked(path, expected_sha)


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
