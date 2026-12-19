"""Phase 1 verification: prove every AI component runs locally, offline, at $0.

Usage:  HF_HUB_OFFLINE=1 uv run python scripts/verify_setup.py
"""
import json
import os
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

ROOT = Path(__file__).resolve().parent.parent
M = ROOT / "models"
LLM = M / "mlx-community__Qwen2.5-7B-Instruct-4bit"
EMB = M / "BAAI__bge-small-en-v1.5"
NLI = M / "cross-encoder__nli-deberta-v3-small"

STMT_A = "The blue van arrived at the North Gate at 20:15 on 14 March, before the alarm sounded."
STMT_B = "Officer Reyes logged the blue van entering through the East Gate at 20:15 on 16 March, after the alarm."


def pick_device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def check_embeddings() -> None:
    from sentence_transformers import SentenceTransformer

    t = time.time()
    model = SentenceTransformer(str(EMB), device=pick_device())
    vecs = model.encode([STMT_A, STMT_B], normalize_embeddings=True)
    sim = float(vecs[0] @ vecs[1])
    print(f"[OK] Embeddings  dim={vecs.shape[1]} cosine={sim:.3f}  ({time.time()-t:.1f}s)")
    print("     -> note: high similarity despite conflicting facts = why we need symbolic + NLI checks")


def check_nli() -> None:
    from sentence_transformers import CrossEncoder

    t = time.time()
    model = CrossEncoder(str(NLI), device=pick_device())
    scores = model.predict([(STMT_A, STMT_B)], apply_softmax=True)[0]
    labels = ["contradiction", "entailment", "neutral"]
    best = labels[int(scores.argmax())]
    print(f"[OK] NLI         {dict(zip(labels, [round(float(s), 3) for s in scores]))} -> {best}  ({time.time()-t:.1f}s)")


def check_llm() -> None:
    from mlx_lm import generate, load

    t = time.time()
    model, tok = load(str(LLM))
    load_s = time.time() - t
    messages = [
        {"role": "system", "content": "You are a neutral forensic fact extractor. Output only JSON."},
        {"role": "user", "content": (
            "Extract DATE, LOCATION and SEQUENCE facts from each statement and say whether they conflict. "
            "Never accuse anyone of lying.\n"
            f"Statement A: {STMT_A}\nStatement B: {STMT_B}\n"
            'Return JSON: {"facts_a": [...], "facts_b": [...], "conflicts": [{"category": str, "explanation": str}]}'
        )},
    ]
    prompt = tok.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    t = time.time()
    out = generate(model, tok, prompt=prompt, max_tokens=400, verbose=False)
    gen_s = time.time() - t
    print(f"[OK] Local LLM   load={load_s:.1f}s  generate={gen_s:.1f}s")
    print("-" * 70)
    print(out.strip())
    print("-" * 70)
    try:
        json.loads(out.strip().strip("`").removeprefix("json").strip())
        print("     -> base model returned valid JSON")
    except (json.JSONDecodeError, ValueError):
        print("     -> base model JSON not strict (fine-tuning in Phase 2 will fix this)")


def check_libs() -> None:
    import chromadb  # noqa: F401
    import dateparser
    import fastapi  # noqa: F401
    import langgraph  # noqa: F401
    import networkx  # noqa: F401

    d = dateparser.parse("20:15 on 14 March 2025")
    print(f"[OK] Libraries   chromadb, langgraph, fastapi, networkx, dateparser (parsed -> {d.isoformat()})")


if __name__ == "__main__":
    print("=== Contradiction Hunter - Phase 1 offline verification ===")
    print(f"[..] Torch device: {pick_device()}")
    check_libs()
    check_embeddings()
    check_nli()
    check_llm()
    print("\nAll components ran locally with no external API. Cost: $0.00")
