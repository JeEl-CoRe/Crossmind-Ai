"""Download all local AI models once. After this, the system runs fully offline / air-gapped.

Usage:  uv run python scripts/download_models.py
"""
from pathlib import Path

from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"

MODELS = {
    # Fine-tuning base + local LLM server (Apple MLX, 4-bit, ~4.3 GB)
    "mlx-community/Qwen2.5-7B-Instruct-4bit": "llm",
    # Embeddings for hybrid RAG (~130 MB)
    "BAAI/bge-small-en-v1.5": "embed",
    # Contradiction pre-filter cross-encoder (~140 MB)
    "cross-encoder/nli-deberta-v3-small": "nli",
}


def main() -> None:
    MODELS_DIR.mkdir(exist_ok=True)
    for repo_id, kind in MODELS.items():
        target = MODELS_DIR / repo_id.replace("/", "__")
        print(f"[{kind}] downloading {repo_id} -> {target}")
        snapshot_download(
            repo_id=repo_id,
            local_dir=target,
            allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.py", "tokenizer*", "*.jinja", "spm.model"],
        )
        print(f"[{kind}] done")
    print("\nAll models downloaded. You can now set HF_HUB_OFFLINE=1 and run without internet.")


if __name__ == "__main__":
    main()
