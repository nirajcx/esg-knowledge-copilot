"""Generate the controlled SFT v4 ablation notebook (equal per-example loss weighting).

Reuses the exact checksum-pinned SFT v3 archive (5ea3e98bcd679b27) with identical seed,
parent CPT adapter, batch size, accumulation, LR and epoch count. Only the loss weighting
changes (from token-weighted to equal per-example weighting) so short NOT_FOUND targets
receive full gradient weight, plus an explicit 8-row near_match validation check.
No training runs locally.
"""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .sft_v3 import notebook

V3_VERSION = "5ea3e98bcd679b27"
V3_SHA = "2a74490013aee6b428b219cab43e0d43195f2ae709a695fd0a336d650fe59cf1"


def build_notebook(v3_notebook: Path) -> bytes:
    if hashlib.sha256(v3_notebook.with_name("esg_sft.zip").read_bytes()).hexdigest() != V3_SHA:
        raise ValueError("Unexpected SFT v3 archive digest")
    nb = json.loads(v3_notebook.read_bytes())
    expected = json.loads(notebook(V3_VERSION, V3_SHA, 321))
    # Accept archived Markdown, but reject any changes to code, pins or schedule.
    if [c for c in nb["cells"] if c["cell_type"] == "code"] != [
        c for c in expected["cells"] if c["cell_type"] == "code"
    ]:
        raise ValueError("Unexpected SFT v3 notebook code")
    nb = expected
    replacements = {
        "**Stage B v3 (inline citations + balanced NOT_FOUND, 3 epochs)**": (
            "**Stage B v4 (controlled A/B: equal per-example loss weighting, 3 epochs)**"
        ),
        'CODE_VERSION = "03-sft-v3"': 'CODE_VERSION = "03-sft-v4"',
        '"esg-sft-v3-"': '"esg-sft-v4-"',
        'objective="assistant-only causal LM"': 'objective="assistant-only causal LM (equal per-example)"',
        "Each microbatch contributes in proportion to its valid target count.": (
            "Each example contributes equal weight (1 / len(group)) so short NOT_FOUND targets "
            "are not starved by long multi-sentence prose answers."
        ),
        (
            "            weighted = loss * (n / targets)\n"
            "            weighted.backward()\n"
            "            mean += weighted.item()"
        ): (
            "            weighted = loss / len(group)\n"
            "            weighted.backward()\n"
            "            mean += weighted.item()"
        ),
        "    return samples\n": (
            "    nf_rows = [\n"
            "        (r, seq)\n"
            '        for r, seq in zip(examples["validation"], valid, strict=True)\n'
            '        if r["task"] == "near_match"\n'
            "    ]\n"
            "    nf_hits = 0\n"
            "    for r, (ids, labels) in nf_rows:\n"
            "        prefix = ids[: labels.count(-100)]\n"
            '        prompt = torch.tensor([prefix], device="cuda:0")\n'
            "        res = net.generate(\n"
            "            input_ids=prompt,\n"
            "            attention_mask=torch.ones_like(prompt),\n"
            "            max_new_tokens=64,\n"
            "            do_sample=False,\n"
            "            pad_token_id=tokenizer.eos_token_id,\n"
            "            use_cache=True,\n"
            "        )\n"
            "        resp = tokenizer.decode(res[0, len(prefix) :], skip_special_tokens=True).strip()\n"
            '        if resp == "NOT_FOUND":\n'
            "            nf_hits += 1\n"
            '    print(f"near_match validation NOT_FOUND exact: {nf_hits}/{len(nf_rows)}")\n'
            "    return samples\n"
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
            compile(source, str(v3_notebook), "exec")
            cell["outputs"] = []
            cell["execution_count"] = None
        cell["source"] = source.splitlines(keepends=True)
    missing = [old for old in replacements if hits[old] == 0]
    if missing:
        raise RuntimeError(f"SFT v4 notebook replacement(s) did not match: {missing}")
    return json.dumps(nb, indent=1).encode()


def main() -> Path:
    folder = Path("data/training") / V3_VERSION
    out = folder / "03_sft_v4.ipynb"
    data = build_notebook(folder / "03_sft_v3.ipynb")
    if out.exists() and out.read_bytes() != data:
        out = folder / "03_sft_v4_rebuilt.ipynb"
    if not out.exists() or out.read_bytes() != data:
        with out.open("xb") as stream:
            out.chmod(0o600)
            stream.write(data)
    print(f"Wrote {out} ({len(data)} bytes)")
    return out


if __name__ == "__main__":
    main()
