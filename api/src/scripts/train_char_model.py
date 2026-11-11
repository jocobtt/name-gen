"""Train a conditional character-level GRU for culturally-conditioned name generation.

Usage:
    python scripts/train_char_model.py

Reads:  api/src/train/name_origins.csv
Writes: api/src/train/char_model.pt
"""

from __future__ import annotations

import csv
import pathlib
import time

import torch
import torch.nn as nn
from torch.nn.utils.rnn import pad_sequence
from torch.utils.data import DataLoader, Dataset

# ---------------------------------------------------------------------------
# Paths and constants (keep in sync with char_model.py)
# ---------------------------------------------------------------------------

DATA = pathlib.Path(__file__).parent.parent / "train" / "name_origins.csv"
OUT = pathlib.Path(__file__).parent.parent / "train" / "char_model.pt"

VOCAB = ["<S>", "<E>"] + list("abcdefghijklmnopqrstuvwxyz")
ORIGINS = sorted([
    "arabic", "celtic", "eastasian", "germanic", "greek",
    "hebrew", "latin", "nordic", "sanskrit", "slavic",
])

_START = 0
_END = 1
_PAD = -100   # ignored by CrossEntropyLoss
_char2idx = {c: i for i, c in enumerate(VOCAB)}

# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------

class NameDataset(Dataset):
    def __init__(self, rows: list[tuple[str, str]]):
        self.samples: list[tuple[torch.Tensor, torch.Tensor, torch.Tensor]] = []
        for name, origin in rows:
            if origin not in ORIGINS:
                continue
            origin_idx = torch.tensor(ORIGINS.index(origin), dtype=torch.long)
            chars = [_char2idx.get(c, None) for c in name.lower() if c.isalpha()]
            chars = [c for c in chars if c is not None]
            if len(chars) < 2:
                continue
            inp = torch.tensor([_START] + chars, dtype=torch.long)
            tgt = torch.tensor(chars + [_END], dtype=torch.long)
            self.samples.append((inp, tgt, origin_idx))

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int):
        return self.samples[idx]


def collate(batch):
    inps, tgts, orig = zip(*batch)
    inps_pad = pad_sequence(inps, batch_first=True, padding_value=0)
    tgts_pad = pad_sequence(tgts, batch_first=True, padding_value=_PAD)
    orig_t = torch.stack(orig)
    return inps_pad, tgts_pad, orig_t


# ---------------------------------------------------------------------------
# Model (inline copy so training script is self-contained)
# ---------------------------------------------------------------------------

class ConditionalCharGRU(nn.Module):
    def __init__(self, vocab_size, n_origins, char_emb_dim, origin_emb_dim, hidden_dim, n_layers):
        super().__init__()
        self.char_emb = nn.Embedding(vocab_size, char_emb_dim)
        self.origin_emb = nn.Embedding(n_origins, origin_emb_dim)
        self.gru = nn.GRU(
            char_emb_dim + origin_emb_dim,
            hidden_dim, n_layers,
            batch_first=True,
            dropout=0.3 if n_layers > 1 else 0.0,
        )
        self.fc = nn.Linear(hidden_dim, vocab_size)

    def forward(self, char_seq, origin_idx, hidden=None):
        char_e = self.char_emb(char_seq)
        orig_e = self.origin_emb(origin_idx).unsqueeze(1).expand(-1, char_seq.size(1), -1)
        x = torch.cat([char_e, orig_e], dim=-1)
        out, hidden = self.gru(x, hidden)
        return self.fc(out), hidden


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def main() -> None:
    rows: list[tuple[str, str]] = [(r[0], r[1]) for r in csv.reader(DATA.open(encoding="utf-8")) if len(r) >= 2]
    print(f"Loaded {len(rows)} name-origin pairs from {DATA.name}")

    dataset = NameDataset(rows)
    print(f"Valid training samples: {len(dataset)}")

    cfg = dict(
        vocab_size=len(VOCAB),
        n_origins=len(ORIGINS),
        char_emb_dim=32,
        origin_emb_dim=16,
        hidden_dim=128,
        n_layers=2,
    )

    model = ConditionalCharGRU(**cfg)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.003)
    criterion = nn.CrossEntropyLoss(ignore_index=_PAD)

    loader = DataLoader(dataset, batch_size=64, shuffle=True, collate_fn=collate, drop_last=False)

    epochs = 500
    t0 = time.time()
    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for inp, tgt, orig in loader:
            logits, _ = model(inp, orig)
            # logits: (batch, seq_len, vocab_size) — reshape for cross-entropy
            loss = criterion(logits.reshape(-1, logits.size(-1)), tgt.reshape(-1))
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()
            total_loss += loss.item()

        if epoch % 100 == 0:
            avg = total_loss / len(loader)
            elapsed = time.time() - t0
            print(f"Epoch {epoch:4d}/{epochs}  loss={avg:.4f}  elapsed={elapsed:.0f}s")

    torch.save(
        {
            "model": model.state_dict(),
            "config": cfg,
            "meta": {"vocab": VOCAB, "origins": ORIGINS},
        },
        OUT,
    )
    size_kb = OUT.stat().st_size // 1024
    print(f"Saved → {OUT}  ({size_kb} KB)")


if __name__ == "__main__":
    main()
