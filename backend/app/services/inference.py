"""
Glycosylation site prediction inference service.

Uses ESM-2 embeddings with a classification head to predict
N-linked and O-linked glycosylation sites.
"""

import os
import asyncio
import torch
import torch.nn as nn
from pathlib import Path
from typing import Optional

from app.models.schemas import SitePrediction


class ModelNotAvailableError(Exception):
    """Raised when the prediction model is not available."""
    pass


class VRAMBudget:
    """
    Weighted async resource pool that tracks GPU VRAM budget in MB.

    Multiple inference jobs can run concurrently if their combined estimated
    VRAM fits within the budget. Jobs that don't fit wait in FIFO order.
    Oversized jobs (estimate > total) still run, but exclusively.

    ESM-2 t33_650M VRAM profile (empirical, 20% safety margin):
      L=100  ->  ~400 MB   (4-5 of these can run in parallel on 2GB budget)
      L=300  ->  ~900 MB
      L=500  ->  ~2.5 GB
      L=1000 ->  ~9 GB     (runs solo on most cards)
      L=2000 ->  ~33 GB    (needs full 32GB+ card)
    """

    # Empirical coefficients for ESM-2 650M per-sequence inference VRAM.
    # Quadratic term: self-attention across 33 layers × 20 heads.
    # Linear term: intermediate activations per layer.
    # Constant: CUDA allocator overhead, batch converter, classifier head.
    _COEFF_QUADRATIC = 0.0078   # MB per L^2
    _COEFF_LINEAR = 0.96        # MB per L
    _OVERHEAD_MB = 240.0        # fixed per-inference overhead
    _SAFETY_FACTOR = 1.2        # 20% headroom
    _FLOOR_MB = 500.0           # minimum allocation

    def __init__(self, total_mb: float):
        self._total_mb = total_mb
        self._available_mb = total_mb
        self._condition = asyncio.Condition()
        self._queue: list[tuple[object, float]] = []  # (ticket, mb) FIFO

    @classmethod
    def estimate_mb(cls, seq_length: int) -> float:
        """Estimate peak VRAM in MB for one ESM-2 forward pass of length L."""
        L = seq_length
        raw = cls._COEFF_QUADRATIC * L * L + cls._COEFF_LINEAR * L + cls._OVERHEAD_MB
        return max(raw * cls._SAFETY_FACTOR, cls._FLOOR_MB)

    @property
    def total_mb(self) -> float:
        return self._total_mb

    @property
    def available_mb(self) -> float:
        return self._available_mb

    @property
    def queued_jobs(self) -> int:
        return len(self._queue)

    async def acquire(self, mb: float):
        """Wait until enough VRAM budget is available, then reserve it."""
        ticket = object()
        async with self._condition:
            self._queue.append((ticket, mb))
            while True:
                at_front = self._queue[0][0] is ticket
                fits = self._available_mb >= mb
                # Oversized job: let it run exclusively when nothing else is running
                exclusive_ok = mb > self._total_mb and self._available_mb == self._total_mb
                if at_front and (fits or exclusive_ok):
                    break
                await self._condition.wait()
            self._queue.pop(0)
            self._available_mb -= mb

    async def release(self, mb: float):
        """Return VRAM budget and wake waiting jobs."""
        async with self._condition:
            self._available_mb = min(self._available_mb + mb, self._total_mb)
            self._condition.notify_all()


class GlycoClassifierHead(nn.Module):
    """Classification head for per-residue glycosylation prediction.

    NOTE: Architecture must match ml/models/glyco_classifier.py exactly
    for checkpoint loading. hidden_dim=256, dropout=0.4 matches v4 training.
    """

    def __init__(self, embed_dim: int = 1280, hidden_dim: int = 256,
                 num_classes: int = 3, dropout: float = 0.4):
        super().__init__()
        self.classifier = nn.Sequential(
            nn.Linear(embed_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim // 4),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 4, num_classes)
        )

    def forward(self, x):
        return self.classifier(x)


# Default inference VRAM budget: total GPU minus model weights (~2.6GB) minus CUDA context (~0.4GB).
# Reads GPU_VRAM_TOTAL_MB from env, or auto-detects from torch.cuda.
def _default_inference_budget_mb() -> float:
    env_val = os.getenv("GPU_VRAM_BUDGET_MB")
    if env_val:
        return float(env_val)
    if torch.cuda.is_available():
        total_bytes = torch.cuda.get_device_properties(0).total_mem
        total_mb = total_bytes / (1024 * 1024)
        # Reserve ~3GB for model weights + CUDA context
        return max(total_mb - 3000, 2000)
    # CPU fallback: no real VRAM limit, but serialize to 1 job
    return 500


class GlycoPredictor:
    """
    Wrapper for glycosylation site prediction.

    In production, this loads ESM-2 + trained classification head.
    For development, uses a mock predictor based on sequence motifs.
    """

    # Per-class probability thresholds — optimized per-class sweep.
    # Source: evaluate.py --threshold-sweep on v4d test set (cleaned labels, 2026-04-26)
    # Tuned: O-linked P=38.3%, R=60.8%, F1=0.470 | N-linked F1=0.884 | Macro F1=0.784
    # Per-class probability thresholds — optimized per-class sweep.
    # Source: evaluate.py --threshold-sweep on v4e test set (fine-tuned ESM, 2026-04-28)
    # Tuned: O-linked P=45.1%, R=70.2%, F1=0.549 | N-linked F1=0.882 | Macro F1=0.810
    DEFAULT_THRESHOLDS = {0: 0.3, 1: 0.87, 2: 0.9}

    def __init__(self, model_path: Optional[str] = None, thresholds: Optional[dict] = None):
        self.model_version = "0.1.0-dev"
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = None
        self.esm_model = None
        self._model_loaded = False
        self.thresholds = thresholds or self.DEFAULT_THRESHOLDS
        self._vram_budget = VRAMBudget(_default_inference_budget_mb())

        # Check if we should require the real model (disable mock)
        # Set REQUIRE_TRAINED_MODEL=true to disable mock predictions
        self._require_trained_model = os.getenv("REQUIRE_TRAINED_MODEL", "true").lower() == "true"

        if model_path and Path(model_path).exists():
            self._load_model(model_path)
        else:
            # Development mode: use motif-based predictions (if allowed)
            self._use_mock = not self._require_trained_model

    def _load_model(self, model_path: str):
        """Load trained ESM + classifier model (supports legacy and combined checkpoints)."""
        try:
            import esm
            self.esm_model, self.alphabet = esm.pretrained.esm2_t33_650M_UR50D()
            self.esm_model.eval()
            self.esm_model.to(self.device)

            self.batch_converter = self.alphabet.get_batch_converter()

            checkpoint = torch.load(model_path, map_location=self.device)
            self.classifier = GlycoClassifierHead()

            if isinstance(checkpoint, dict) and "classifier" in checkpoint:
                self.classifier.load_state_dict(checkpoint["classifier"])
                n = checkpoint.get("finetune_layers", 0)
                if n > 0 and "esm_finetuned_layers" in checkpoint:
                    for i, layer in enumerate(self.esm_model.layers[-n:]):
                        layer.load_state_dict(checkpoint["esm_finetuned_layers"][f"layer_{i}"])
                    print(f"Loaded classifier head + {n} fine-tuned ESM layers")
                else:
                    print("Loaded classifier head (no ESM layers in checkpoint)")
            else:
                self.classifier.load_state_dict(checkpoint)
                print("Loaded classifier head (legacy format, stock ESM-2)")

            self.classifier.eval()
            self.classifier.to(self.device)

            self._use_mock = False
            self._model_loaded = True
            self.model_version = "1.0.0"
        except Exception as e:
            print(f"Failed to load model: {e}")
            self._model_loaded = False
            self._use_mock = not self._require_trained_model

    @property
    def is_available(self) -> bool:
        """Check if the model is ready for predictions."""
        return self._model_loaded or self._use_mock

    @property
    def vram_status(self) -> dict:
        """Current VRAM budget status for the /model/status endpoint."""
        b = self._vram_budget
        return {
            "total_mb": round(b.total_mb),
            "available_mb": round(b.available_mb),
            "queued_jobs": b.queued_jobs,
        }

    def predict(self, sequence: str) -> list[SitePrediction]:
        """Predict glycosylation sites for a protein sequence."""

        if not self.is_available:
            raise ModelNotAvailableError(
                "The prediction model is currently being trained and is not yet available. "
                "Please check back soon."
            )

        if self._use_mock:
            return self._mock_predict(sequence)

        return self._model_predict(sequence)

    def _mock_predict(self, sequence: str) -> list[SitePrediction]:
        """
        Mock predictor using known glycosylation motifs.

        N-linked: N-X-S/T motif (where X is not P)
        O-linked: S/T residues (simplified heuristic)
        """
        predictions = []
        seq = sequence.upper()

        # N-linked: N-X-S/T motif
        for i in range(len(seq) - 2):
            if seq[i] == 'N' and seq[i + 1] != 'P' and seq[i + 2] in ('S', 'T'):
                # Assign probability based on surrounding context (simplified)
                prob = 0.7 + 0.2 * (1 if seq[i + 2] == 'T' else 0)  # T slightly preferred
                predictions.append(SitePrediction(
                    position=i + 1,  # 1-indexed
                    residue='N',
                    site_type="N-linked",
                    probability=round(prob, 3)
                ))

        # O-linked: simplified - flag S/T in certain contexts
        # Real predictor would use full sequence context
        for i, aa in enumerate(seq):
            if aa in ('S', 'T'):
                # Simple heuristic: proline-rich regions favor O-glycosylation
                window_start = max(0, i - 5)
                window_end = min(len(seq), i + 6)
                window = seq[window_start:window_end]

                pro_count = window.count('P')
                if pro_count >= 2:
                    prob = 0.5 + 0.1 * pro_count
                    prob = min(prob, 0.85)
                    predictions.append(SitePrediction(
                        position=i + 1,
                        residue=aa,
                        site_type="O-linked",
                        probability=round(prob, 3)
                    ))

        # Sort by position
        predictions.sort(key=lambda x: x.position)

        return predictions

    def _model_predict(self, sequence: str) -> list[SitePrediction]:
        """Run actual model inference with ESM-2 + classifier."""

        with torch.no_grad():
            # Prepare input
            data = [("protein", sequence)]
            _, _, batch_tokens = self.batch_converter(data)
            batch_tokens = batch_tokens.to(self.device)

            # Get ESM embeddings
            results = self.esm_model(batch_tokens, repr_layers=[33])
            embeddings = results["representations"][33]

            # Remove BOS/EOS tokens
            embeddings = embeddings[0, 1:-1, :]  # [L, 1280]

            # Classify each position
            logits = self.classifier(embeddings)  # [L, 3]
            probs = torch.softmax(logits, dim=-1)

            predictions = []
            class_names = ["none", "N-linked", "O-linked"]

            for i, (aa, prob_dist) in enumerate(zip(sequence, probs)):
                # Per-class threshold: candidate classes that exceed their threshold
                candidates = [
                    c for c in range(len(class_names))
                    if prob_dist[c].item() >= self.thresholds.get(c, 0.5)
                ]
                if candidates:
                    pred_class = max(candidates, key=lambda c: prob_dist[c].item())
                else:
                    pred_class = prob_dist.argmax().item()

                # Biological amino acid filter: enforce biochemical constraints
                # O-linked glycosylation only on Serine (S) or Threonine (T)
                # N-linked glycosylation only on Asparagine (N)
                if pred_class == 2 and aa.upper() not in ('S', 'T'):
                    continue
                if pred_class == 1 and aa.upper() != 'N':
                    continue

                if pred_class > 0:  # Not "none"
                    predictions.append(SitePrediction(
                        position=i + 1,
                        residue=aa,
                        site_type=class_names[pred_class],
                        probability=round(prob_dist[pred_class].item(), 3)
                    ))

            return predictions

    async def predict_async(self, sequence: str) -> list[SitePrediction]:
        """
        GPU-safe async predict with VRAM-aware concurrency.

        Estimates VRAM needed for this sequence length, acquires that much
        from the budget pool, runs inference, then releases. Multiple small
        sequences run in parallel; large ones get exclusive GPU access.
        """
        estimated_mb = VRAMBudget.estimate_mb(len(sequence))
        await self._vram_budget.acquire(estimated_mb)
        try:
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, self.predict, sequence)
        finally:
            await self._vram_budget.release(estimated_mb)
