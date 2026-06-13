"""Conditional character-level GRU for culturally-conditioned name generation."""

from __future__ import annotations

import pathlib
import random
from typing import Optional

import torch
import torch.nn as nn

VOCAB = ["<S>", "<E>"] + list("abcdefghijklmnopqrstuvwxyz")  # 28 tokens
ORIGINS = sorted([
    "arabic", "celtic", "eastasian", "germanic", "greek",
    "hebrew", "latin", "nordic", "sanskrit", "slavic",
])

_START = 0
_END = 1
_char2idx = {c: i for i, c in enumerate(VOCAB)}
_idx2char = {i: c for i, c in enumerate(VOCAB)}

_MODEL_PATH = pathlib.Path(__file__).parent.parent / "train" / "char_model.pt"
_model: Optional["ConditionalCharGRU"] = None
_meta: Optional[dict] = None


class ConditionalCharGRU(nn.Module):
    def __init__(
        self,
        vocab_size: int = 28,
        n_origins: int = 10,
        char_emb_dim: int = 32,
        origin_emb_dim: int = 16,
        hidden_dim: int = 128,
        n_layers: int = 2,
    ):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.n_layers = n_layers
        self.char_emb = nn.Embedding(vocab_size, char_emb_dim)
        self.origin_emb = nn.Embedding(n_origins, origin_emb_dim)
        self.gru = nn.GRU(
            char_emb_dim + origin_emb_dim,
            hidden_dim,
            n_layers,
            batch_first=True,
            dropout=0.3 if n_layers > 1 else 0.0,
        )
        self.fc = nn.Linear(hidden_dim, vocab_size)

    def forward(
        self,
        char_seq: torch.Tensor,       # (batch, seq_len)
        origin_idx: torch.Tensor,     # (batch,)
        hidden: Optional[torch.Tensor] = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        char_e = self.char_emb(char_seq)                          # (batch, seq_len, char_emb_dim)
        orig_e = self.origin_emb(origin_idx).unsqueeze(1)         # (batch, 1, origin_emb_dim)
        orig_e = orig_e.expand(-1, char_seq.size(1), -1)          # (batch, seq_len, origin_emb_dim)
        x = torch.cat([char_e, orig_e], dim=-1)                   # (batch, seq_len, char+origin)
        out, hidden = self.gru(x, hidden)                         # (batch, seq_len, hidden)
        logits = self.fc(out)                                      # (batch, seq_len, vocab_size)
        return logits, hidden


def _load() -> tuple["ConditionalCharGRU", dict]:
    global _model, _meta
    if _model is None:
        if not _MODEL_PATH.exists():
            raise FileNotFoundError(
                f"Char model not found at {_MODEL_PATH}. "
                "Run: python scripts/train_char_model.py"
            )
        checkpoint = torch.load(_MODEL_PATH, map_location="cpu", weights_only=False)
        _meta = checkpoint["meta"]
        cfg = checkpoint.get("config", {})
        _model = ConditionalCharGRU(
            vocab_size=cfg.get("vocab_size", 28),
            n_origins=cfg.get("n_origins", 10),
            char_emb_dim=cfg.get("char_emb_dim", 32),
            origin_emb_dim=cfg.get("origin_emb_dim", 16),
            hidden_dim=cfg.get("hidden_dim", 128),
            n_layers=cfg.get("n_layers", 2),
        )
        _model.load_state_dict(checkpoint["model"])
        _model.eval()
    return _model, _meta  # type: ignore[return-value]


def generate_names(
    origin: str,
    n: int = 5,
    temperature: float = 0.85,
    max_len: int = 14,
) -> list[str]:
    """Generate n baby names conditioned on cultural origin.

    Args:
        origin: One of the 10 supported origin labels (see ORIGINS).
        n: How many names to return.
        temperature: Sampling temperature (0.6=conservative, 1.0=creative).
        max_len: Maximum character length before forced stop.

    Returns:
        Deduplicated list of title-cased name strings.
    """
    model, meta = _load()
    origin_clean = origin.strip().lower()
    origins_list: list[str] = meta.get("origins", ORIGINS)

    if origin_clean not in origins_list:
        # Silently fall back to closest match
        origin_clean = min(origins_list, key=lambda o: abs(len(o) - len(origin_clean)))

    origin_tensor = torch.tensor([origins_list.index(origin_clean)], dtype=torch.long)

    results: list[str] = []
    seen: set[str] = set()
    max_attempts = n * 20

    with torch.no_grad():
        for _ in range(max_attempts):
            if len(results) >= n:
                break

            chars = [_START]
            hidden = None

            for _ in range(max_len):
                inp = torch.tensor([[chars[-1]]], dtype=torch.long)
                logits, hidden = model(inp, origin_tensor, hidden)
                logits = logits[0, 0] / max(temperature, 1e-6)
                probs = torch.softmax(logits, dim=-1)
                next_char = torch.multinomial(probs, 1).item()
                if next_char == _END:
                    break
                chars.append(next_char)  # type: ignore[arg-type]

            name_str = "".join(
                _idx2char.get(c, "") for c in chars[1:]  # skip START
                if c not in (_START, _END) and _idx2char.get(c, "") not in ("<S>", "<E>")
            )
            name_title = name_str.title()
            if len(name_str) >= 3 and name_title not in seen:
                seen.add(name_title)
                results.append(name_title)

    return results
