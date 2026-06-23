"""
core/model.py — MELUSINA model loader

Lazy singleton: model ładuje się przy pierwszym wywołaniu generate().
Obsługuje:
  - AMD ROCm (RX 9060 XT / RDNA4) — env vars ustawiane przed importem torch
  - NVIDIA CUDA
  - CPU fallback (float32, wolny ale działa)
"""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

# ── ROCm env vars — MUSZĄ być ustawione przed importem torch ─────────────────
# (kopiowane z ~/Jjfp-core-v1/training/finetune.py)
def _set_rocm_env() -> None:
    os.environ.setdefault("HSA_ENABLE_SDMA",          "0")
    os.environ.setdefault("ROCR_VISIBLE_DEVICES",     "0")
    os.environ.setdefault("PYTORCH_HIP_ALLOC_CONF",   "max_split_size_mb:512")
    os.environ.setdefault("HSA_OVERRIDE_GFX_VERSION",  "11.0.0")

_set_rocm_env()

# ── Stałe ─────────────────────────────────────────────────────────────────────
BASE_MODEL_ID  = "Qwen/Qwen2.5-1.5B-Instruct"
LORA_ADAPTER   = "jarohullowicki/Melusina-1.5B-JFP"
LOCAL_ADAPTER  = os.path.expanduser("~/Jjfp-core-v1/jfp-lora-adapter")

JFP_SYSTEM_PROMPT = (
    "You are JFP-Core-v1, a deterministic AI engine governed by Jaro Flash Protocol "
    "v16E.0.0. You never confabulate. Unknown = SIGNAL_UNKNOWN. "
    "Every output is structured and auditable."
)

MAX_NEW_TOKENS = 256
TEMPERATURE    = 0.1


# ── Singleton state ───────────────────────────────────────────────────────────
_model     = None
_tokenizer = None
_device    = None
_status    = "not_loaded"   # not_loaded | loading | ready | error | mock
_error_msg = ""


def status() -> str:
    """Zwróć aktualny status modelu."""
    return _status

def error() -> str:
    return _error_msg

def is_loaded() -> bool:
    return _status == "ready"

def device_info() -> str:
    if _device is None:
        return "N/A"
    return str(_device)


# ── Ładowanie modelu ──────────────────────────────────────────────────────────

def load(
    prefer_local: bool = True,
    force_cpu: bool = False,
    verbose: bool = True,
) -> bool:
    """
    Załaduj model. Zwraca True jeśli sukces.

    Args:
        prefer_local: najpierw spróbuj lokalnego adaptera z ~/Jjfp-core-v1/
        force_cpu:    wymuś CPU nawet jeśli GPU dostępne
        verbose:      drukuj postęp
    """
    global _model, _tokenizer, _device, _status, _error_msg

    if _status == "ready":
        return True
    if _status == "loading":
        if verbose:
            print("⏳ Model już się ładuje…")
        return False

    _status = "loading"

    def _log(msg: str) -> None:
        if verbose:
            print(msg, flush=True)

    try:
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import PeftModel

        # ── Wybór urządzenia ──────────────────────────────────────────────
        if force_cpu:
            device = "cpu"
            dtype  = torch.float32
        elif torch.cuda.is_available():
            device = "cuda"
            dtype  = torch.bfloat16
            _log(f"  GPU: {torch.cuda.get_device_name(0)}")
        else:
            device = "cpu"
            dtype  = torch.float32
            _log("  ⚠ GPU niedostępne — używam CPU (wolniej)")

        _device = device

        # ── Tokenizer ─────────────────────────────────────────────────────
        _log(f"[1/3] Ładuję tokenizer ({BASE_MODEL_ID})…")
        tok = AutoTokenizer.from_pretrained(
            BASE_MODEL_ID,
            trust_remote_code=True,
        )

        # ── Base model ────────────────────────────────────────────────────
        _log(f"[2/3] Ładuję model bazowy ({BASE_MODEL_ID})…")
        base = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL_ID,
            torch_dtype=dtype,
            device_map=device,
            trust_remote_code=True,
        )

        # ── LoRA adapter ──────────────────────────────────────────────────
        adapter_path = LOCAL_ADAPTER if (prefer_local and os.path.isdir(LOCAL_ADAPTER)) else LORA_ADAPTER
        _log(f"[3/3] Ładuję adapter LoRA ({adapter_path})…")
        model = PeftModel.from_pretrained(base, adapter_path)
        model.eval()

        _tokenizer = tok
        _model     = model
        _status    = "ready"
        _log(f"✅ MELUSINA gotowa  [{device.upper()} · {dtype}]")
        return True

    except ImportError as e:
        _error_msg = f"Brak zależności: {e}\nZainstaluj: pip install torch transformers peft"
        _status    = "error"
        if verbose:
            print(f"✗ {_error_msg}")
        return False

    except Exception as e:
        _error_msg = str(e)
        _status    = "error"
        if verbose:
            print(f"✗ Błąd ładowania modelu: {e}")
        return False


# ── Generowanie ───────────────────────────────────────────────────────────────

def generate(
    user_message: str,
    system_prompt: str = JFP_SYSTEM_PROMPT,
    max_new_tokens: int = MAX_NEW_TOKENS,
    temperature: float = TEMPERATURE,
) -> str:
    """
    Wygeneruj odpowiedź modelu.
    Jeśli model nie załadowany — zwraca None (caller decyduje o fallback).
    """
    if not is_loaded():
        return None

    try:
        import torch

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_message},
        ]
        text = _tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = _tokenizer(text, return_tensors="pt").to(_device)

        t0 = time.time()
        with torch.no_grad():
            out = _model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                do_sample=(temperature > 0),
                pad_token_id=_tokenizer.eos_token_id,
            )
        elapsed = time.time() - t0

        new_tokens = out[0][inputs["input_ids"].shape[1]:]
        reply = _tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
        return reply or None

    except Exception as e:
        return f"[model error] {e}"


def generate_or_mock(
    user_message: str,
    mock_fn,
    system_prompt: str = JFP_SYSTEM_PROMPT,
    **kwargs,
) -> tuple[str, str]:
    """
    Spróbuj prawdziwego modelu, fallback na mock_fn.
    Zwraca (odpowiedź, źródło) gdzie źródło to 'model' lub 'mock'.
    """
    if is_loaded():
        reply = generate(user_message, system_prompt, **kwargs)
        if reply:
            return reply, "model"
    return mock_fn(user_message), "mock"


# ── Info ──────────────────────────────────────────────────────────────────────

def info() -> dict:
    """Zwróć słownik z informacjami o modelu."""
    return {
        "status":       _status,
        "base_model":   BASE_MODEL_ID,
        "lora_adapter": LORA_ADAPTER,
        "local_adapter": LOCAL_ADAPTER,
        "device":       device_info(),
        "error":        _error_msg or None,
    }
