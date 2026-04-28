"""
Glycosylation Site Classifier Model

Uses ESM-2 pretrained embeddings with a task-specific classification head
to predict N-linked and O-linked glycosylation sites.
"""

import torch
import torch.nn as nn
from typing import Optional


class GlycoClassifierHead(nn.Module):
    """
    Classification head for per-residue glycosylation prediction.

    Takes ESM-2 embeddings [batch, seq_len, embed_dim] and outputs
    per-residue class probabilities [batch, seq_len, num_classes].
    """

    def __init__(
        self,
        embed_dim: int = 1280,
        hidden_dim: int = 256,
        num_classes: int = 3,
        dropout: float = 0.4
    ):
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

        # Initialize weights
        self._init_weights()

    def _init_weights(self):
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                if module.bias is not None:
                    nn.init.zeros_(module.bias)

    def forward(self, embeddings: torch.Tensor) -> torch.Tensor:
        """
        Args:
            embeddings: [batch, seq_len, embed_dim] ESM embeddings

        Returns:
            logits: [batch, seq_len, num_classes] classification logits
        """
        return self.classifier(embeddings)


class GlycoESMClassifier(nn.Module):
    """
    Full model: ESM-2 encoder + GlycoClassifierHead

    The ESM encoder can be frozen or fine-tuned.
    """

    def __init__(
        self,
        esm_model_name: str = "esm2_t33_650M_UR50D",
        num_classes: int = 3,
        freeze_esm: bool = True,
        finetune_layers: int = 0
    ):
        super().__init__()

        import esm

        # Load ESM model
        self.esm, self.alphabet = esm.pretrained.load_model_and_alphabet(esm_model_name)
        self.batch_converter = self.alphabet.get_batch_converter()

        # Get embedding dimension from ESM config
        self.embed_dim = self.esm.embed_dim

        # Classification head
        self.classifier = GlycoClassifierHead(
            embed_dim=self.embed_dim,
            num_classes=num_classes
        )

        # Freeze ESM layers
        if freeze_esm:
            for param in self.esm.parameters():
                param.requires_grad = False

            # Optionally unfreeze last N layers
            if finetune_layers > 0:
                for layer in self.esm.layers[-finetune_layers:]:
                    for param in layer.parameters():
                        param.requires_grad = True

    def forward(
        self,
        tokens: torch.Tensor,
        repr_layer: int = 33
    ) -> torch.Tensor:
        """
        Args:
            tokens: [batch, seq_len] tokenized sequences
            repr_layer: which ESM layer to extract representations from

        Returns:
            logits: [batch, seq_len, num_classes]
        """
        # Get ESM representations
        results = self.esm(tokens, repr_layers=[repr_layer])
        embeddings = results["representations"][repr_layer]

        # Remove BOS and EOS tokens
        embeddings = embeddings[:, 1:-1, :]

        # Classify
        logits = self.classifier(embeddings)

        return logits

    def predict(self, sequence: str, device: torch.device) -> dict:
        """
        Predict glycosylation sites for a single sequence.

        Returns dict with predictions per position.
        """
        self.eval()

        with torch.no_grad():
            data = [("protein", sequence)]
            _, _, batch_tokens = self.batch_converter(data)
            batch_tokens = batch_tokens.to(device)

            logits = self.forward(batch_tokens)
            probs = torch.softmax(logits, dim=-1)

            predictions = []
            class_names = ["none", "N-linked", "O-linked"]

            for i, (aa, prob_dist) in enumerate(zip(sequence, probs[0])):
                pred_class = prob_dist.argmax().item()
                predictions.append({
                    "position": i + 1,
                    "residue": aa,
                    "predicted_class": class_names[pred_class],
                    "probabilities": {
                        name: prob_dist[j].item()
                        for j, name in enumerate(class_names)
                    }
                })

            return predictions
