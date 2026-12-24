"""Run private inference with the verified Stage B adapter on Apple Silicon."""

import argparse
import json
import os
import re
import sys
import time
from zipfile import ZipFile

from backend.app.services.evidence import TAG, CheckedReply, Evidence, check_reply
from ml.data_preparation.passages import unsafe
from ml.data_preparation.sft import SYSTEM

from .assets import BASE, ROOT, SFT, prepare, verify
from .retrieval import Index, Source, load_corpus


def diagnostic():
    """Replay the first Section 10 prompt without exposing the reference answer."""
    path = ROOT / "data/training/d747c663e6f7dcf0/esg_sft.zip"
    verify(path, "e2ebef6e9392e3a7199f58cd8aa50d73e6ebf8f0100b9a66d57d4af594dac872")
    with ZipFile(path) as pack:
        row = json.loads(pack.read("sft_validation.jsonl").splitlines()[0])
    return row["question"], [Source(s["file"], s["location"], s["quote"]) for s in row["sources"]]


FORMAT_LINE = (
    "Format: Quote each supporting sentence verbatim followed immediately by [S1] or [S2]. "
    "If unsupported, reply exactly: NOT_FOUND"
)


def messages(question: str, sources: list[Source], *, format_cue: bool = True):
    records = "\n".join(
        f"[S{i}] {src.file} ({src.location}): {src.quote}" for i, src in enumerate(sources, 1)
    )
    user = f"Evidence:\n{records}\n\nQuestion: {question}"
    if format_cue:
        user += f"\n{FORMAT_LINE}"
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user},
    ]


def _pair_alignment(clause: str, text: str) -> int:
    from backend.app.services.answer_checks import _topic

    ov = len(_topic(clause).intersection(_topic(text)))
    sc_q = set(re.findall(r"\bscope\s*([123])\b", clause, re.I))
    sc_t = set(re.findall(r"\bscope\s*([123])\b", text, re.I))
    return ov + (len(sc_q.intersection(sc_t)) if sc_q else 0)


def order_evidence_for_question(
    question: str, sources: list[Source]
) -> tuple[list[Source], list[int]]:
    """Order up to two authorized records so the best/first-clause match sits at [S1].

    Returns (ordered_sources, perm) where ordered_sources[k] == sources[perm[k]].
    Strictly preserves original order on ties and never modifies source text or metadata.
    """
    if len(sources) != 2:
        return list(sources), list(range(len(sources)))
    from backend.app.services.retrieval import split_clauses

    clauses = split_clauses(question)
    if len(clauses) >= 2:
        keep = _pair_alignment(clauses[0], sources[0].quote) + _pair_alignment(
            clauses[1], sources[1].quote
        )
        swap = _pair_alignment(clauses[0], sources[1].quote) + _pair_alignment(
            clauses[1], sources[0].quote
        )
        perm = [1, 0] if swap > keep else [0, 1]
    else:
        a = _pair_alignment(question, sources[0].quote)
        b = _pair_alignment(question, sources[1].quote)
        perm = [1, 0] if b > a else [0, 1]
    return [sources[i] for i in perm], perm


def ordered_prompt(question: str, sources: list[Source]):
    """Use prompt positions for synthetic record numbers. Preserve real source locations."""
    ordered, perm = order_evidence_for_question(question, sources)
    if all(s.file == "record" and s.location == str(i) for i, s in enumerate(sources, 1)):
        ordered = [Source("record", str(i), s.quote, s.year) for i, s in enumerate(ordered, 1)]
    return messages(question, ordered), perm


def _remap_tags(text: str, perm: list[int]) -> str:
    """Translate only valid prompt labels. Invalid tags remain visible to the verifier."""
    labels = {f"S{i}": f"S{pos + 1}" for i, pos in enumerate(perm, 1)}
    return TAG.sub(lambda m: f"[{labels.get(m[1], m[1])}]", text)


def respond(question, sources, generate):
    """Only process evidence already visible to the caller. Return review candidates."""
    if not question.strip() or len(question) > 800 or unsafe(question) or "<|" in question:
        raise ValueError(
            "Enter a short ESG question without personal data or embedded instructions."
        )
    if len(sources) > 2 or any(
        unsafe(s.quote) or "<|" in s.quote or not s.quote.strip() for s in sources
    ):
        raise ValueError("Invalid evidence for the two-record prompt.")
    years = set(re.findall(r"\b(?:19|20)\d{2}\b", question))
    if len(years) > 1:
        return CheckedReply(
            "needs_clarification", "Please specify one reporting year.", "multiple_years"
        )
    year = int(next(iter(years))) if years else None
    records = [Evidence(s.quote, s.year) for s in sources]
    if not sources or year is not None and not any(s.year == year for s in sources):
        return check_reply("", records, requested_year=year)
    chat, perm = ordered_prompt(question, list(sources))
    answer = _remap_tags(generate(chat), perm)
    result = check_reply(answer, records, requested_year=year)
    if result.status == "candidate":
        # Check literal numbers against cited text only. No arithmetic or unit inference.
        support = " ".join(sources[int(tag[1:]) - 1].quote for tag in result.citations)
        numbers = r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?"
        if set(re.findall(numbers, result.answer)) - set(re.findall(numbers, support)):
            return CheckedReply(
                "unsupported",
                "I could not verify the numbers in the cited text.",
                "unsupported_number",
            )
    return result


class LocalModel:
    def __init__(self):
        prepare()
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        if not torch.backends.mps.is_available():
            raise RuntimeError(
                "Apple GPU unavailable. Run in a native macOS terminal with Metal access."
            )
        self.tokenizer = AutoTokenizer.from_pretrained(BASE, local_files_only=True)
        base = AutoModelForCausalLM.from_pretrained(
            BASE,
            local_files_only=True,
            use_safetensors=True,
            dtype=torch.float16,
            low_cpu_mem_usage=True,
        )
        self.model = (
            PeftModel.from_pretrained(base, str(SFT), is_trainable=False, local_files_only=True)
            .to("mps")
            .eval()
        )
        self.model.requires_grad_(False)
        adapter_size = sum(p.numel() for n, p in self.model.named_parameters() if "lora_" in n)
        if adapter_size != 1089536 or any(p.device.type != "mps" for p in self.model.parameters()):
            raise RuntimeError("Incomplete adapter or GPU placement")
        print(
            f"Qwen SFT · Apple MPS · {adapter_size:,} adapter parameters · offline", file=sys.stderr
        )

    def generate(self, chat):
        torch = self.torch
        ids = self.tokenizer.apply_chat_template(
            chat, tokenize=True, return_dict=False, add_generation_prompt=True, return_tensors="pt"
        )
        if ids.shape[1] > 1024:
            raise ValueError("Evidence exceeds the local prompt budget. Narrow the question.")
        ids = ids.to("mps")
        with torch.inference_mode():
            result = self.model.generate(
                input_ids=ids,
                attention_mask=torch.ones_like(ids),
                max_new_tokens=128,
                do_sample=False,
                temperature=None,
                top_p=None,
                top_k=None,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        completion = result[0, ids.shape[1] :].tolist()
        return self.tokenizer.decode(completion, skip_special_tokens=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ask", help="Ask one question using the internal corpus.")
    mode.add_argument(
        "--demo", action="store_true", help="Run a known diagnostic with fixed evidence."
    )
    args = parser.parse_args()
    model = None

    def generate(chat):
        nonlocal model
        if model is None:
            start = time.perf_counter()
            model = LocalModel()
            print(f"Loaded in {time.perf_counter() - start:.1f}s", file=sys.stderr)
        return model.generate(chat)

    index = None if args.demo else Index(load_corpus())
    while True:
        if args.demo:
            q, sources = diagnostic()
            print(q)
        else:
            try:
                q = (
                    args.ask
                    if args.ask is not None
                    else input("ESG question (/quit to exit)> ").strip()
                )
            except (KeyboardInterrupt, EOFError):
                break
            if q == "/quit":
                break
            if len(q) > 800:
                print("Question exceeds 800 characters.", file=sys.stderr)
                if args.ask is not None:
                    raise SystemExit(2)
                continue
            sources = index.search(q)
        try:
            start = time.perf_counter()
            reply = respond(q, sources, generate)
            print(f"[{reply.status}] {reply.answer}")
            for tag in reply.citations:
                src = sources[int(tag[1:]) - 1]
                print(f"[{tag}] {src.file} · {src.location}\n{src.quote}")
            print(f"Response time {time.perf_counter() - start:.2f}s", file=sys.stderr)
        except ValueError as error:
            if args.demo or args.ask is not None:
                raise
            print(error, file=sys.stderr)
        if args.demo or args.ask is not None:
            break


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, ImportError, OSError) as error:
        raise SystemExit(str(error)) from error
