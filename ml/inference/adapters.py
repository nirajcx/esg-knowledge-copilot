"""Shared base model reuse with bounded, synchronized per-tenant LoRA adapter serving.

All model operations run strictly offline on Apple Silicon MPS. A single lock
serializes adapter selection, loading, eviction and generation so concurrent requests
can never execute against another tenant's adapter.
"""

from __future__ import annotations

import hashlib
import os
import sys
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from ml.inference.assets import BASE, SFT, prepare

SHARED_ADAPTER_NAME = "shared_sft"
SHARED_MODEL_VERSION = "esg-sft-20261222-200057"
EXPECTED_LORA_PARAMS = 1_089_536


class AdapterUnavailableError(RuntimeError):
    """Raised when a requested adapter cannot be safely verified or loaded."""

    def __init__(self, message: str, *, code: str = "adapter_unavailable"):
        super().__init__(message)
        self.code = code


class ModelBusyError(RuntimeError):
    """Raised when the local inference lock is already held by another request."""


@dataclass(frozen=True)
class AdapterKey:
    tenant_id: str
    dataset_id: str
    run_id: str
    adapter_sha256: str

    def peft_name(self) -> str:
        raw = f"{self.tenant_id}:{self.dataset_id}:{self.run_id}:{self.adapter_sha256}"
        return "t_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


class RealPeftBackend:
    """Offline Apple MPS backend sharing one pinned Qwen2.5-1.5B base across adapters."""

    def __init__(self):
        prepare()
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not torch.backends.mps.is_available():
            raise RuntimeError(
                "Apple GPU unavailable. Run in a native macOS terminal with Metal access."
            )
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(BASE, local_files_only=True)
        base = AutoModelForCausalLM.from_pretrained(
            BASE,
            local_files_only=True,
            use_safetensors=True,
            dtype=torch.float16,
            low_cpu_mem_usage=True,
        )
        self.model = (
            PeftModel.from_pretrained(
                base,
                str(SFT),
                adapter_name=SHARED_ADAPTER_NAME,
                is_trainable=False,
                local_files_only=True,
            )
            .to("mps")
            .eval()
        )
        self.model.requires_grad_(False)
        print(
            f"Qwen base + shared SFT · Apple MPS · offline ({SHARED_MODEL_VERSION})",
            file=sys.stderr,
        )

    def load_adapter(self, directory: Path, peft_name: str) -> None:
        self.model.load_adapter(
            str(directory),
            adapter_name=peft_name,
            is_trainable=False,
            local_files_only=True,
        )
        # Ensure newly loaded LoRA weights are placed on MPS in eval/frozen mode.
        self.model.to("mps")
        self.model.eval()
        self.model.requires_grad_(False)

    def set_adapter(self, peft_name: str) -> None:
        self.model.set_adapter(peft_name)
        active = getattr(self.model, "active_adapter", None)
        if active != peft_name:
            raise AdapterUnavailableError(
                f"Adapter switch failed: expected {peft_name}, got {active}",
                code="adapter_switch_failed",
            )

    def delete_adapter(self, peft_name: str) -> None:
        if peft_name == SHARED_ADAPTER_NAME:
            return
        if hasattr(self.model, "peft_config") and peft_name in self.model.peft_config:
            self.model.set_adapter(SHARED_ADAPTER_NAME)
            self.model.delete_adapter(peft_name)
        if hasattr(self.torch, "mps") and hasattr(self.torch.mps, "empty_cache"):
            self.torch.mps.empty_cache()

    def generate(self, messages: list[dict], *, max_new_tokens: int = 128) -> str:
        torch = self.torch
        ids = self.tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            return_dict=False,
            add_generation_prompt=True,
            return_tensors="pt",
        )
        if ids.shape[1] > 1024:
            raise ValueError("Evidence exceeds the local prompt budget. Narrow the question.")
        ids = ids.to("mps")
        with torch.inference_mode():
            result = self.model.generate(
                input_ids=ids,
                attention_mask=torch.ones_like(ids),
                max_new_tokens=max_new_tokens,
                do_sample=False,
                temperature=None,
                top_p=None,
                top_k=None,
                pad_token_id=self.tokenizer.eos_token_id,
            )
        completion = result[0, ids.shape[1] :].tolist()
        return self.tokenizer.decode(completion, skip_special_tokens=True).strip()


class AdapterManager:
    """Thread-safe, bounded LRU cache of verified tenant LoRA adapters on one base model."""

    def __init__(
        self,
        *,
        max_adapters: int = 4,
        backend_factory=RealPeftBackend,
        verifier=None,
    ):
        if max_adapters < 1:
            raise ValueError("max_adapters must be >= 1")
        self.max_adapters = max_adapters
        self._backend_factory = backend_factory
        self._verifier = verifier
        self._lock = Lock()
        self._backend = None
        self._loaded: OrderedDict[AdapterKey, str] = OrderedDict()

    def _ensure_backend(self):
        if self._backend is None:
            self._backend = self._backend_factory()
        return self._backend

    def _evict_if_needed(self) -> None:
        while len(self._loaded) >= self.max_adapters:
            old_key, old_name = self._loaded.popitem(last=False)
            if self._backend is not None:
                self._backend.delete_adapter(old_name)
            del old_key

    def _verify_path(self, key: AdapterKey, store_root: Path | str | None) -> Path:
        if self._verifier is not None:
            return self._verifier(key, store_root)
        from backend.app.services.adapter_store import AdapterStoreError, verify_stored_adapter

        try:
            stored = verify_stored_adapter(
                tenant_id=key.tenant_id,
                dataset_id=key.dataset_id,
                run_id=key.run_id,
                expected_sha256=key.adapter_sha256,
                root=store_root,
            )
            return stored.directory
        except AdapterStoreError as exc:
            raise AdapterUnavailableError(str(exc), code=exc.code) from exc

    def generate_base(self, messages: list[dict]) -> str:
        """Disable all PEFT weights only while holding the shared inference lock."""
        with self._lock:
            backend = self._ensure_backend()
            backend.set_adapter(SHARED_ADAPTER_NAME)
            with backend.model.disable_adapter():
                return backend.generate(messages)

    def generate_shared(self, messages: list[dict], *, blocking: bool = False) -> str:
        """Generate with the pinned shared Stage B adapter."""
        if not self._lock.acquire(blocking=blocking):
            raise ModelBusyError("Local model busy")
        try:
            backend = self._ensure_backend()
            backend.set_adapter(SHARED_ADAPTER_NAME)
            return backend.generate(messages)
        finally:
            self._lock.release()

    def generate_tenant(
        self,
        key: AdapterKey,
        messages: list[dict],
        *,
        store_root: Path | str | None = None,
        blocking: bool = False,
    ) -> str:
        """Verify, load if needed, switch safely and generate with one tenant adapter."""
        if not self._lock.acquire(blocking=blocking):
            raise ModelBusyError("Local model busy")
        try:
            # Always re-verify on disk before loading. Cached entries were verified on load
            # and are explicitly evicted on rollback, retirement, or source deletion.
            peft_name = self._loaded.get(key)
            if peft_name is None:
                directory = self._verify_path(key, store_root)
                backend = self._ensure_backend()
                self._evict_if_needed()
                peft_name = key.peft_name()
                backend.load_adapter(directory, peft_name)
                self._loaded[key] = peft_name
            else:
                backend = self._ensure_backend()
                self._loaded.move_to_end(key)
            backend.set_adapter(peft_name)
            return backend.generate(messages)
        finally:
            self._lock.release()

    def evict(
        self,
        *,
        run_id: str | None = None,
        dataset_id: str | None = None,
        tenant_id: str | None = None,
        adapter_sha256: str | None = None,
    ) -> list[AdapterKey]:
        """Evict matching cached tenant adapters from memory and delete from PEFT."""
        with self._lock:
            removed: list[AdapterKey] = []
            for key in list(self._loaded.keys()):
                if run_id is not None and key.run_id != str(run_id):
                    continue
                if dataset_id is not None and key.dataset_id != str(dataset_id):
                    continue
                if tenant_id is not None and key.tenant_id != str(tenant_id):
                    continue
                if adapter_sha256 is not None and key.adapter_sha256 != str(adapter_sha256):
                    continue
                peft_name = self._loaded.pop(key)
                if self._backend is not None:
                    self._backend.delete_adapter(peft_name)
                removed.append(key)
            return removed

    def loaded_adapters(self) -> list[AdapterKey]:
        """Return currently cached tenant adapter keys (LRU to MRU)."""
        with self._lock:
            return list(self._loaded.keys())

    def reset_for_tests(self) -> None:
        with self._lock:
            self._loaded.clear()
            self._backend = None
