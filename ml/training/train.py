"""
Training script for Glycosylation Site Predictor

Usage:
    python train.py --config config.yaml
"""

import argparse
import yaml
from pathlib import Path
from datetime import datetime
from contextlib import nullcontext

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingWarmRestarts, LinearLR, SequentialLR
from torch.utils.tensorboard import SummaryWriter

import pandas as pd
import numpy as np
from tqdm import tqdm
from sklearn.metrics import precision_recall_fscore_support, roc_auc_score

import sys
sys.path.append(str(Path(__file__).parent.parent))

from models.glyco_classifier import GlycoClassifierHead


class FocalLoss(nn.Module):
    """
    Focal Loss for imbalanced classification.

    Down-weights easy examples so the model focuses on hard misclassifications
    (e.g., rare O-linked sites buried among 99.3% "none" residues).

    FL(p_t) = -alpha_t * (1 - p_t)^gamma * log(p_t)
    """

    def __init__(
        self,
        weight: torch.Tensor = None,
        gamma: float = 2.0,
        label_smoothing: float = 0.0,
        ignore_index: int = -100,
    ):
        super().__init__()
        self.gamma = gamma
        self.label_smoothing = label_smoothing
        self.ignore_index = ignore_index
        self.register_buffer("weight", weight)

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """
        Args:
            logits: [N, C] raw class scores
            targets: [N] ground-truth class indices
        """
        # Mask out padding tokens
        mask = targets != self.ignore_index
        logits = logits[mask]
        targets = targets[mask]

        if logits.numel() == 0:
            return logits.sum()  # no valid tokens

        num_classes = logits.size(-1)

        # Optional label smoothing: blend one-hot with uniform
        with torch.no_grad():
            smooth = torch.zeros_like(logits)
            smooth.fill_(self.label_smoothing / (num_classes - 1))
            smooth.scatter_(1, targets.unsqueeze(1), 1.0 - self.label_smoothing)

        log_probs = torch.log_softmax(logits, dim=-1)
        probs = log_probs.exp()

        # Gather probability of the true class
        p_t = probs.gather(1, targets.unsqueeze(1)).squeeze(1)

        # Focal modulating factor
        focal_weight = (1.0 - p_t) ** self.gamma

        # Per-class alpha weighting
        if self.weight is not None:
            alpha_t = self.weight[targets]
            focal_weight = focal_weight * alpha_t

        # Combine: focal weight * smoothed cross-entropy
        loss = -(focal_weight.unsqueeze(1) * smooth * log_probs).sum(dim=-1)
        return loss.mean()


class GlycosylationDataset(Dataset):
    """Dataset for glycosylation site prediction."""

    def __init__(
        self,
        data_path: str,
        alphabet,
        max_seq_length: int = 1024
    ):
        self.data = pd.read_csv(data_path)
        self.alphabet = alphabet
        self.max_seq_length = max_seq_length

        # Build batch converter
        self.batch_converter = alphabet.get_batch_converter()

    def __len__(self):
        return len(self.data)

    def __getitem__(self, idx):
        row = self.data.iloc[idx]
        sequence = row["sequence"][:self.max_seq_length]
        labels_str = row["labels"][:self.max_seq_length]

        # Convert label string to tensor
        # '0' = no site, '1' = N-linked, '2' = O-linked
        labels = torch.tensor([int(c) for c in labels_str], dtype=torch.long)

        return sequence, labels


def collate_fn(batch, alphabet):
    """Custom collate function to handle variable length sequences."""
    sequences, labels_list = zip(*batch)

    # Prepare for ESM batch converter
    data = [(f"seq_{i}", seq) for i, seq in enumerate(sequences)]
    _, _, tokens = alphabet.get_batch_converter()(data)

    # Pad labels to match token length (excluding BOS/EOS)
    max_len = max(len(l) for l in labels_list)
    padded_labels = torch.full((len(labels_list), max_len), -100, dtype=torch.long)

    for i, labels in enumerate(labels_list):
        padded_labels[i, :len(labels)] = labels

    return tokens, padded_labels


def compute_metrics(preds, labels, num_classes=3):
    """Compute classification metrics."""
    # Flatten and remove padding
    mask = labels != -100
    preds_flat = preds[mask].cpu().numpy()
    labels_flat = labels[mask].cpu().numpy()

    # Precision, recall, F1 per class
    precision, recall, f1, support = precision_recall_fscore_support(
        labels_flat, preds_flat, labels=list(range(num_classes)), zero_division=0
    )

    metrics = {
        "precision_none": precision[0],
        "precision_n_linked": precision[1],
        "precision_o_linked": precision[2],
        "recall_none": recall[0],
        "recall_n_linked": recall[1],
        "recall_o_linked": recall[2],
        "f1_none": f1[0],
        "f1_n_linked": f1[1],
        "f1_o_linked": f1[2],
        "f1_macro": f1.mean(),
        "support_n_linked": support[1],
        "support_o_linked": support[2],
    }

    return metrics


def train_epoch(model, esm_model, train_loader, optimizer, criterion, device, config, scaler=None):
    """Train for one epoch."""
    finetune_layers = config["model"].get("finetune_layers", 0)
    model.train()
    if finetune_layers > 0:
        esm_model.train()
    else:
        esm_model.eval()

    use_amp = scaler is not None
    total_loss = 0
    all_preds = []
    all_labels = []

    pbar = tqdm(train_loader, desc="Training")

    for step, (tokens, labels) in enumerate(pbar):
        tokens = tokens.to(device)
        labels = labels.to(device)

        # Get ESM embeddings — allow gradients when fine-tuning ESM layers
        grad_ctx = torch.no_grad() if finetune_layers == 0 else nullcontext()
        with grad_ctx:
            with torch.amp.autocast("cuda", enabled=use_amp):
                results = esm_model(tokens, repr_layers=[33])
                embeddings = results["representations"][33][:, 1:-1, :]

        # Forward pass through classifier
        with torch.amp.autocast("cuda", enabled=use_amp):
            logits = model(embeddings)
            loss = criterion(logits.view(-1, 3), labels.view(-1))
            loss = loss / config["training"]["gradient_accumulation_steps"]

        # Backward pass with scaled gradients
        if scaler:
            scaler.scale(loss).backward()
        else:
            loss.backward()

        if (step + 1) % config["training"]["gradient_accumulation_steps"] == 0:
            if scaler:
                scaler.step(optimizer)
                scaler.update()
            else:
                optimizer.step()
            optimizer.zero_grad()

        total_loss += loss.item() * config["training"]["gradient_accumulation_steps"]

        # Collect predictions (flatten to 1D to handle variable seq lengths)
        preds = logits.argmax(dim=-1)
        all_preds.append(preds.view(-1))
        all_labels.append(labels.view(-1))

        pbar.set_postfix({"loss": loss.item()})

    # Compute metrics
    all_preds = torch.cat(all_preds, dim=0)
    all_labels = torch.cat(all_labels, dim=0)
    metrics = compute_metrics(all_preds, all_labels)
    metrics["loss"] = total_loss / len(train_loader)

    return metrics


@torch.no_grad()
def evaluate(model, esm_model, val_loader, criterion, device, use_amp=False):
    """Evaluate on validation set."""
    model.eval()
    esm_model.eval()

    total_loss = 0
    all_preds = []
    all_labels = []

    for tokens, labels in tqdm(val_loader, desc="Evaluating"):
        tokens = tokens.to(device)
        labels = labels.to(device)

        with torch.amp.autocast("cuda", enabled=use_amp):
            # Get ESM embeddings
            results = esm_model(tokens, repr_layers=[33])
            embeddings = results["representations"][33][:, 1:-1, :]

            # Forward pass
            logits = model(embeddings)

            # Compute loss
            loss = criterion(logits.view(-1, 3), labels.view(-1))

        total_loss += loss.item()

        # Collect predictions (flatten to 1D to handle variable seq lengths)
        preds = logits.argmax(dim=-1)
        all_preds.append(preds.view(-1))
        all_labels.append(labels.view(-1))

    # Compute metrics
    all_preds = torch.cat(all_preds, dim=0)
    all_labels = torch.cat(all_labels, dim=0)
    metrics = compute_metrics(all_preds, all_labels)
    metrics["loss"] = total_loss / len(val_loader)

    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str, default="config.yaml")
    args = parser.parse_args()

    # Load config
    with open(args.config) as f:
        config = yaml.safe_load(f)

    # Setup device
    device = torch.device(config["hardware"]["device"])
    print(f"Using device: {device}")

    # Load ESM model
    print("Loading ESM-2 model...")
    import esm
    esm_model, alphabet = esm.pretrained.esm2_t33_650M_UR50D()
    esm_model = esm_model.to(device)
    esm_model.eval()

    # Freeze ESM
    for param in esm_model.parameters():
        param.requires_grad = False

    # Optionally unfreeze last N ESM transformer layers
    finetune_layers = config["model"].get("finetune_layers", 0)
    if finetune_layers > 0:
        for layer in esm_model.layers[-finetune_layers:]:
            for param in layer.parameters():
                param.requires_grad = True
        print(f"Unfroze last {finetune_layers} ESM layers for fine-tuning")

    # Create classifier head
    model = GlycoClassifierHead(
        embed_dim=esm_model.embed_dim,
        num_classes=config["model"]["num_classes"],
        dropout=config["model"].get("dropout", 0.4)
    ).to(device)

    # Resume from checkpoint if specified
    resume_path = config["training"].get("resume_from")
    if resume_path:
        checkpoint_file = Path(resume_path)
        if not checkpoint_file.is_absolute():
            checkpoint_file = Path(__file__).parent / checkpoint_file
        checkpoint = torch.load(checkpoint_file, map_location=device, weights_only=True)
        if isinstance(checkpoint, dict) and "classifier" in checkpoint:
            model.load_state_dict(checkpoint["classifier"])
            n = checkpoint.get("finetune_layers", 0)
            if n > 0 and "esm_finetuned_layers" in checkpoint:
                for i, layer in enumerate(esm_model.layers[-n:]):
                    layer.load_state_dict(checkpoint["esm_finetuned_layers"][f"layer_{i}"])
                print(f"Resumed head + {n} fine-tuned ESM layers from {resume_path}")
            else:
                print(f"Resumed head weights from {resume_path}")
        else:
            model.load_state_dict(checkpoint)
            print(f"Resumed head weights from {resume_path} (legacy format)")

    # Create datasets
    print("Loading datasets...")
    train_dataset = GlycosylationDataset(
        config["data"]["train_path"],
        alphabet,
        config["data"]["max_seq_length"]
    )
    val_dataset = GlycosylationDataset(
        config["data"]["val_path"],
        alphabet,
        config["data"]["max_seq_length"]
    )

    # Create data loaders
    train_loader = DataLoader(
        train_dataset,
        batch_size=config["training"]["batch_size"],
        shuffle=True,
        collate_fn=lambda b: collate_fn(b, alphabet),
        num_workers=config["hardware"]["num_workers"]
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=config["training"]["batch_size"],
        shuffle=False,
        collate_fn=lambda b: collate_fn(b, alphabet),
        num_workers=config["hardware"]["num_workers"]
    )

    # Loss function with class weights
    class_weights = torch.tensor([
        config["class_weights"]["none"],
        config["class_weights"]["n_linked"],
        config["class_weights"]["o_linked"]
    ]).to(device)

    loss_config = config.get("loss", {})
    loss_type = loss_config.get("type", "cross_entropy")

    if loss_type == "focal":
        criterion = FocalLoss(
            weight=class_weights,
            gamma=loss_config.get("gamma", 2.0),
            label_smoothing=loss_config.get("label_smoothing", 0.0),
            ignore_index=-100,
        )
        print(f"Using FocalLoss (gamma={loss_config.get('gamma', 2.0)}, "
              f"label_smoothing={loss_config.get('label_smoothing', 0.0)})")
    else:
        criterion = nn.CrossEntropyLoss(
            weight=class_weights,
            ignore_index=-100,
            label_smoothing=loss_config.get("label_smoothing", 0.0),
        )
        print(f"Using CrossEntropyLoss (label_smoothing={loss_config.get('label_smoothing', 0.0)})")

    # Optimizer — discriminative LR when fine-tuning ESM layers
    if finetune_layers > 0:
        esm_lr = config["training"].get("esm_learning_rate", config["training"]["learning_rate"] / 10)
        esm_params = [p for p in esm_model.parameters() if p.requires_grad]
        optimizer = AdamW([
            {"params": model.parameters(), "lr": config["training"]["learning_rate"]},
            {"params": esm_params, "lr": esm_lr},
        ], weight_decay=config["training"]["weight_decay"])
        print(f"Optimizer: head LR={config['training']['learning_rate']}, ESM LR={esm_lr}")
    else:
        optimizer = AdamW(
            model.parameters(),
            lr=config["training"]["learning_rate"],
            weight_decay=config["training"]["weight_decay"]
        )

    # Scheduler — linear warmup then cosine decay
    warmup_epochs = config.get("scheduler", {}).get("warmup_epochs", 3)
    total_epochs = config["training"]["epochs"]
    min_lr_ratio = config.get("scheduler", {}).get("min_lr", 1e-6) / config["training"]["learning_rate"]

    warmup_scheduler = LinearLR(
        optimizer, start_factor=0.01, end_factor=1.0, total_iters=warmup_epochs
    )
    cosine_scheduler = CosineAnnealingWarmRestarts(
        optimizer, T_0=max(total_epochs - warmup_epochs, 1), T_mult=1
    )
    scheduler = SequentialLR(
        optimizer,
        schedulers=[warmup_scheduler, cosine_scheduler],
        milestones=[warmup_epochs],
    )
    print(f"Scheduler: {warmup_epochs}-epoch linear warmup → cosine decay")

    # Mixed precision setup
    use_amp = config["hardware"].get("mixed_precision", False) and device.type == "cuda"
    scaler = torch.amp.GradScaler("cuda") if use_amp else None
    if use_amp:
        print("Mixed precision (AMP) enabled")

    # Tensorboard
    run_name = datetime.now().strftime("%Y%m%d_%H%M%S")
    writer = SummaryWriter(log_dir=Path(config["logging"]["log_dir"]) / run_name)

    # Training loop
    best_f1 = 0
    best_f1_o = 0
    patience_counter = 0

    print("Starting training...")
    for epoch in range(config["training"]["epochs"]):
        print(f"\nEpoch {epoch + 1}/{config['training']['epochs']}")

        # Train
        train_metrics = train_epoch(
            model, esm_model, train_loader, optimizer, criterion, device, config, scaler
        )

        # Evaluate
        val_metrics = evaluate(model, esm_model, val_loader, criterion, device, use_amp)

        # Update scheduler
        scheduler.step()

        # Log metrics
        for name, value in train_metrics.items():
            writer.add_scalar(f"train/{name}", value, epoch)
        for name, value in val_metrics.items():
            writer.add_scalar(f"val/{name}", value, epoch)

        print(f"Train Loss: {train_metrics['loss']:.4f}, F1 Macro: {train_metrics['f1_macro']:.4f}")
        print(f"Val Loss: {val_metrics['loss']:.4f}, F1 Macro: {val_metrics['f1_macro']:.4f}")
        print(f"Val N-linked - P: {val_metrics['precision_n_linked']:.3f}, R: {val_metrics['recall_n_linked']:.3f}, F1: {val_metrics['f1_n_linked']:.3f}")
        print(f"Val O-linked - P: {val_metrics['precision_o_linked']:.3f}, R: {val_metrics['recall_o_linked']:.3f}, F1: {val_metrics['f1_o_linked']:.3f}")

        # Build checkpoint dict with classifier head + any fine-tuned ESM layers
        def _build_checkpoint():
            ckpt = {"classifier": model.state_dict(), "finetune_layers": finetune_layers}
            if finetune_layers > 0:
                ckpt["esm_finetuned_layers"] = {
                    f"layer_{i}": layer.state_dict()
                    for i, layer in enumerate(esm_model.layers[-finetune_layers:])
                }
            return ckpt

        # Save best model (macro F1)
        if val_metrics["f1_macro"] > best_f1:
            best_f1 = val_metrics["f1_macro"]
            patience_counter = 0
            torch.save(_build_checkpoint(), f"best_model_{run_name}.pt")
            print(f"Saved best model with F1: {best_f1:.4f}")
        else:
            patience_counter += 1

        # Save best O-linked checkpoint separately
        if val_metrics["f1_o_linked"] > best_f1_o:
            best_f1_o = val_metrics["f1_o_linked"]
            torch.save(_build_checkpoint(), f"best_model_olinked_{run_name}.pt")
            print(f"Saved best O-linked model with F1: {best_f1_o:.4f}")

        # Early stopping
        if patience_counter >= config["training"]["early_stopping_patience"]:
            print("Early stopping triggered")
            break

    writer.close()
    print(f"\nTraining complete. Best macro F1: {best_f1:.4f}, Best O-linked F1: {best_f1_o:.4f}")


if __name__ == "__main__":
    main()
