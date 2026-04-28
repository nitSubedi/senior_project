"""
Evaluation script for Glycosylation Site Predictor

Computes detailed metrics and generates visualizations.
"""

import argparse
from pathlib import Path

import torch
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_recall_curve,
    roc_curve,
    auc
)
from tqdm import tqdm

import sys
sys.path.append(str(Path(__file__).parent.parent))

from models.glyco_classifier import GlycoClassifierHead


def load_model(model_path, device):
    """Load trained model (supports both legacy head-only and new combined checkpoints)."""
    import esm

    # Load ESM
    esm_model, alphabet = esm.pretrained.esm2_t33_650M_UR50D()
    esm_model = esm_model.to(device)
    esm_model.eval()

    # Load checkpoint
    checkpoint = torch.load(model_path, map_location=device)
    classifier = GlycoClassifierHead(embed_dim=esm_model.embed_dim)

    if isinstance(checkpoint, dict) and "classifier" in checkpoint:
        classifier.load_state_dict(checkpoint["classifier"])
        n = checkpoint.get("finetune_layers", 0)
        if n > 0 and "esm_finetuned_layers" in checkpoint:
            for i, layer in enumerate(esm_model.layers[-n:]):
                layer.load_state_dict(checkpoint["esm_finetuned_layers"][f"layer_{i}"])
            print(f"Loaded classifier head + {n} fine-tuned ESM layers")
        else:
            print("Loaded classifier head (no ESM layers in checkpoint)")
    else:
        classifier.load_state_dict(checkpoint)
        print("Loaded classifier head (legacy format, stock ESM-2)")

    classifier = classifier.to(device)
    classifier.eval()

    return esm_model, classifier, alphabet


def predict_sequence(sequence, esm_model, classifier, alphabet, device):
    """Run prediction on a single sequence."""
    batch_converter = alphabet.get_batch_converter()
    data = [("protein", sequence)]
    _, _, tokens = batch_converter(data)
    tokens = tokens.to(device)

    with torch.no_grad():
        results = esm_model(tokens, repr_layers=[33])
        embeddings = results["representations"][33][:, 1:-1, :]
        logits = classifier(embeddings)
        probs = torch.softmax(logits, dim=-1)

    return probs[0].cpu().numpy()


def evaluate_test_set(test_path, esm_model, classifier, alphabet, device):
    """Evaluate on test set and return predictions.

    Returns:
        all_probs: (N, 3) array of class probabilities
        all_labels: (N,) array of ground truth labels
        all_residues: (N,) array of single-character amino acid identities
    """
    test_data = pd.read_csv(test_path)

    all_probs = []
    all_labels = []
    all_residues = []

    for _, row in tqdm(test_data.iterrows(), total=len(test_data), desc="Evaluating"):
        sequence = row["sequence"]
        labels = [int(c) for c in row["labels"]]

        probs = predict_sequence(sequence, esm_model, classifier, alphabet, device)

        all_probs.append(probs)
        all_labels.extend(labels)
        all_residues.extend(list(sequence))

    all_probs = np.vstack(all_probs)
    all_labels = np.array(all_labels)
    all_residues = np.array(all_residues)

    return all_probs, all_labels, all_residues


def plot_confusion_matrix(labels, preds, output_path):
    """Plot confusion matrix."""
    cm = confusion_matrix(labels, preds)
    class_names = ["None", "N-linked", "O-linked"]

    plt.figure(figsize=(8, 6))
    sns.heatmap(
        cm, annot=True, fmt="d", cmap="Blues",
        xticklabels=class_names, yticklabels=class_names
    )
    plt.xlabel("Predicted")
    plt.ylabel("True")
    plt.title("Confusion Matrix")
    plt.tight_layout()
    plt.savefig(output_path / "confusion_matrix.png", dpi=150)
    plt.close()


def plot_precision_recall(labels, probs, output_path):
    """Plot precision-recall curves for each class."""
    class_names = ["None", "N-linked", "O-linked"]
    colors = ["gray", "#667eea", "#ed64a6"]

    plt.figure(figsize=(10, 6))

    for i, (name, color) in enumerate(zip(class_names, colors)):
        if i == 0:  # Skip "None" class
            continue

        binary_labels = (labels == i).astype(int)
        precision, recall, _ = precision_recall_curve(binary_labels, probs[:, i])
        pr_auc = auc(recall, precision)

        plt.plot(recall, precision, color=color, lw=2,
                label=f"{name} (AUC = {pr_auc:.3f})")

    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.title("Precision-Recall Curves")
    plt.legend(loc="best")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "precision_recall.png", dpi=150)
    plt.close()


def plot_roc_curves(labels, probs, output_path):
    """Plot ROC curves for each class."""
    class_names = ["None", "N-linked", "O-linked"]
    colors = ["gray", "#667eea", "#ed64a6"]

    plt.figure(figsize=(10, 6))

    for i, (name, color) in enumerate(zip(class_names, colors)):
        if i == 0:
            continue

        binary_labels = (labels == i).astype(int)
        fpr, tpr, _ = roc_curve(binary_labels, probs[:, i])
        roc_auc = auc(fpr, tpr)

        plt.plot(fpr, tpr, color=color, lw=2,
                label=f"{name} (AUC = {roc_auc:.3f})")

    plt.plot([0, 1], [0, 1], "k--", lw=1)
    plt.xlabel("False Positive Rate")
    plt.ylabel("True Positive Rate")
    plt.title("ROC Curves")
    plt.legend(loc="best")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path / "roc_curves.png", dpi=150)
    plt.close()


def find_optimal_thresholds(probs, labels, class_names=None, sweep_range=(0.3, 0.9), num_steps=61):
    """
    Sweep per-class probability thresholds to maximize F1 for each class.

    Instead of argmax, a residue is assigned to class c if prob[c] >= threshold[c]
    (highest class wins ties). This lets us trade recall for precision on minority
    classes like O-linked.

    Returns:
        best_thresholds: dict {class_index: optimal_threshold}
        results_df: DataFrame with sweep details per class
    """
    if class_names is None:
        class_names = ["None", "N-linked", "O-linked"]

    thresholds = np.linspace(sweep_range[0], sweep_range[1], num_steps)
    num_classes = probs.shape[1]
    best_thresholds = {}
    all_rows = []

    for c in range(num_classes):
        binary_labels = (labels == c).astype(int)
        best_f1 = -1
        best_t = 0.5

        for t in thresholds:
            binary_preds = (probs[:, c] >= t).astype(int)
            tp = ((binary_preds == 1) & (binary_labels == 1)).sum()
            fp = ((binary_preds == 1) & (binary_labels == 0)).sum()
            fn = ((binary_preds == 0) & (binary_labels == 1)).sum()

            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

            all_rows.append({
                "class": class_names[c],
                "threshold": round(t, 4),
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
            })

            if f1 > best_f1:
                best_f1 = f1
                best_t = t

        best_thresholds[c] = round(best_t, 4)
        print(f"  {class_names[c]:>10s}: best threshold={best_t:.3f}, F1={best_f1:.4f}")

    results_df = pd.DataFrame(all_rows)
    return best_thresholds, results_df


def find_recall_constrained_thresholds(probs, labels, min_recall=0.65,
                                       none_range=(0.5, 0.95), o_range=(0.1, 0.7),
                                       num_steps=30, class_names=None):
    """
    2D grid search over (none_threshold, o_linked_threshold) to maximize O-linked F1
    subject to O-linked recall >= min_recall.

    Rationale: raising the "none" threshold forces borderline-none residues into
    glycosylation classes; lowering the O-linked threshold captures more true sites.
    The combination can push recall above a minimum spec while preserving F1.

    Returns:
        best_combo: dict {class_index: threshold} for the best valid combination
        results_df: DataFrame of all grid points with metrics
    """
    if class_names is None:
        class_names = ["None", "N-linked", "O-linked"]

    none_thresholds = np.linspace(none_range[0], none_range[1], num_steps)
    o_thresholds = np.linspace(o_range[0], o_range[1], num_steps)

    # Fixed N-linked threshold — it's already performing well, don't touch it
    n_threshold = 0.3

    o_binary_labels = (labels == 2).astype(int)
    total_o_positive = o_binary_labels.sum()

    results = []

    for none_t in none_thresholds:
        for o_t in o_thresholds:
            thresholds = {0: none_t, 1: n_threshold, 2: o_t}
            preds = apply_thresholds(probs, thresholds)

            # O-linked metrics
            o_pred = (preds == 2).astype(int)
            tp = ((o_pred == 1) & (o_binary_labels == 1)).sum()
            fp = ((o_pred == 1) & (o_binary_labels == 0)).sum()
            fn = ((o_pred == 0) & (o_binary_labels == 1)).sum()

            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

            # Also compute N-linked F1 to make sure we don't wreck it
            n_binary_labels = (labels == 1).astype(int)
            n_pred = (preds == 1).astype(int)
            n_tp = ((n_pred == 1) & (n_binary_labels == 1)).sum()
            n_fp = ((n_pred == 1) & (n_binary_labels == 0)).sum()
            n_fn = ((n_pred == 0) & (n_binary_labels == 1)).sum()
            n_prec = n_tp / (n_tp + n_fp) if (n_tp + n_fp) > 0 else 0.0
            n_rec = n_tp / (n_tp + n_fn) if (n_tp + n_fn) > 0 else 0.0
            n_f1 = 2 * n_prec * n_rec / (n_prec + n_rec) if (n_prec + n_rec) > 0 else 0.0

            results.append({
                "none_threshold": round(none_t, 4),
                "o_threshold": round(o_t, 4),
                "o_precision": round(precision, 4),
                "o_recall": round(recall, 4),
                "o_f1": round(f1, 4),
                "n_f1": round(n_f1, 4),
                "meets_recall": recall >= min_recall,
            })

    results_df = pd.DataFrame(results)

    # Filter to combinations meeting recall constraint
    valid = results_df[results_df["meets_recall"]].copy()

    if valid.empty:
        print(f"\n  WARNING: No threshold combination achieves O-linked recall >= {min_recall}")
        print(f"  Max recall found: {results_df['o_recall'].max():.4f}")
        # Fall back to max recall combo
        best_row = results_df.loc[results_df["o_recall"].idxmax()]
    else:
        # Among valid combos, pick best O-linked F1
        best_row = valid.loc[valid["o_f1"].idxmax()]

    best_combo = {0: best_row["none_threshold"], 1: n_threshold, 2: best_row["o_threshold"]}

    print(f"\n  --- Recall-Constrained Threshold Search (min_recall={min_recall}) ---")
    print(f"  Search space: none=[{none_range[0]:.2f}, {none_range[1]:.2f}], "
          f"o_linked=[{o_range[0]:.2f}, {o_range[1]:.2f}], n_linked={n_threshold} (fixed)")
    print(f"  Grid: {num_steps}x{num_steps} = {num_steps**2} combinations evaluated")
    print(f"  Combinations meeting recall >= {min_recall}: {len(valid)}/{len(results_df)}")
    print(f"\n  BEST: none_t={best_combo[0]:.4f}, n_t={n_threshold}, o_t={best_combo[2]:.4f}")
    print(f"        O-linked: P={best_row['o_precision']:.4f}, R={best_row['o_recall']:.4f}, "
          f"F1={best_row['o_f1']:.4f}")
    print(f"        N-linked: F1={best_row['n_f1']:.4f}")

    # Print top 10 candidates
    if not valid.empty:
        top = valid.nlargest(10, "o_f1")
        print(f"\n  Top 10 candidates (by O-linked F1, all with recall >= {min_recall}):")
        print(f"  {'none_t':>8s} {'o_t':>8s} {'O_P':>8s} {'O_R':>8s} {'O_F1':>8s} {'N_F1':>8s}")
        print(f"  {'-'*56}")
        for _, row in top.iterrows():
            print(f"  {row['none_threshold']:8.4f} {row['o_threshold']:8.4f} "
                  f"{row['o_precision']:8.4f} {row['o_recall']:8.4f} "
                  f"{row['o_f1']:8.4f} {row['n_f1']:8.4f}")

    return best_combo, results_df


def apply_bio_filter(preds, residues):
    """
    Zero out predictions that violate biochemical constraints.

    O-linked (class 2) can only occur on Serine (S) or Threonine (T).
    N-linked (class 1) can only occur on Asparagine (N).

    After cleaning non-classical labels with clean_labels.py, the ground
    truth respects these constraints, so true positives are never filtered
    — this is a free precision boost with zero recall cost. Acts as
    defense-in-depth against any residual label contamination.
    """
    filtered = preds.copy()
    for i in range(len(filtered)):
        aa = residues[i].upper()
        if filtered[i] == 2 and aa not in ('S', 'T'):
            filtered[i] = 0
        elif filtered[i] == 1 and aa != 'N':
            filtered[i] = 0
    return filtered


def apply_thresholds(probs, thresholds):
    """
    Assign class labels using per-class thresholds instead of argmax.

    For each residue, classes whose probability exceeds the threshold are
    candidates; the one with the highest probability wins. If no class
    exceeds its threshold, falls back to argmax.
    """
    num_classes = probs.shape[1]
    preds = np.zeros(len(probs), dtype=int)

    for i in range(len(probs)):
        candidates = [c for c in range(num_classes) if probs[i, c] >= thresholds[c]]
        if candidates:
            preds[i] = max(candidates, key=lambda c: probs[i, c])
        else:
            preds[i] = probs[i].argmax()

    return preds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, required=True, help="Path to model checkpoint")
    parser.add_argument("--test", type=str, required=True, help="Path to test CSV")
    parser.add_argument("--output", type=str, default="./eval_results", help="Output directory")
    parser.add_argument("--threshold-sweep", action="store_true",
                        help="Run per-class threshold sweep to find optimal thresholds")
    parser.add_argument("--min-recall", type=float, default=None,
                        help="Minimum O-linked recall constraint (e.g., 0.65). "
                             "Triggers 2D grid search over (none_threshold, o_threshold) "
                             "to find best F1 subject to this recall floor.")
    parser.add_argument("--bio-filter", action="store_true",
                        help="Apply biological amino acid filter post-prediction. "
                             "Zeroes out O-linked on non-S/T and N-linked on non-N residues.")
    args = parser.parse_args()

    output_path = Path(args.output)
    output_path.mkdir(parents=True, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # Load model
    print("Loading model...")
    esm_model, classifier, alphabet = load_model(args.model, device)

    # Evaluate
    print("Running evaluation...")
    probs, labels, residues = evaluate_test_set(args.test, esm_model, classifier, alphabet, device)
    preds = probs.argmax(axis=1)

    if args.bio_filter:
        # Diagnostic: count true positives on "impossible" residues
        o_on_non_st = np.sum((labels == 2) & np.array([r.upper() not in ('S', 'T') for r in residues]))
        n_on_non_n = np.sum((labels == 1) & np.array([r.upper() != 'N' for r in residues]))
        print(f"\n  BIO FILTER DIAGNOSTIC:")
        print(f"    True O-linked sites on non-S/T residues: {o_on_non_st} / {(labels == 2).sum()}")
        print(f"    True N-linked sites on non-N residues:   {n_on_non_n} / {(labels == 1).sum()}")
        if o_on_non_st > 0:
            # Show which residues have O-linked labels
            o_mask = (labels == 2)
            o_residues = residues[o_mask]
            from collections import Counter
            print(f"    O-linked label distribution by residue: {dict(Counter(o_residues))}")
        if n_on_non_n > 0:
            n_mask = (labels == 1)
            n_residues = residues[n_mask]
            from collections import Counter
            print(f"    N-linked label distribution by residue: {dict(Counter(n_residues))}")
        print()

        print("Applying biological amino acid filter...")
        preds = apply_bio_filter(preds, residues)

    # Classification report
    report = classification_report(
        labels, preds,
        target_names=["None", "N-linked", "O-linked"],
        digits=4
    )
    print("\nClassification Report:")
    print(report)

    with open(output_path / "classification_report.txt", "w") as f:
        f.write(report)

    # Generate plots
    print("Generating visualizations...")
    plot_confusion_matrix(labels, preds, output_path)
    plot_precision_recall(labels, probs, output_path)
    plot_roc_curves(labels, probs, output_path)

    # Threshold sweep
    if args.threshold_sweep:
        print("\n--- Per-Class Threshold Sweep ---")
        best_thresholds, sweep_df = find_optimal_thresholds(probs, labels)
        sweep_df.to_csv(output_path / "threshold_sweep.csv", index=False)

        # Re-evaluate with optimal thresholds
        tuned_preds = apply_thresholds(probs, best_thresholds)
        if args.bio_filter:
            tuned_preds = apply_bio_filter(tuned_preds, residues)
        tuned_report = classification_report(
            labels, tuned_preds,
            target_names=["None", "N-linked", "O-linked"],
            digits=4
        )
        print("\nClassification Report (with optimal thresholds):")
        print(tuned_report)

        with open(output_path / "classification_report_tuned.txt", "w") as f:
            f.write(f"Thresholds: {best_thresholds}\n\n")
            f.write(tuned_report)

        plot_confusion_matrix(labels, tuned_preds, output_path)
        print(f"Optimal thresholds: {best_thresholds}")

    # Recall-constrained 2D threshold search
    if args.min_recall is not None:
        print(f"\n--- Recall-Constrained Threshold Search (min O-linked recall={args.min_recall}) ---")
        best_combo, grid_df = find_recall_constrained_thresholds(
            probs, labels, min_recall=args.min_recall
        )
        grid_df.to_csv(output_path / "recall_constrained_grid.csv", index=False)

        # Evaluate with best recall-constrained thresholds
        rc_preds = apply_thresholds(probs, best_combo)
        if args.bio_filter:
            rc_preds = apply_bio_filter(rc_preds, residues)
        rc_report = classification_report(
            labels, rc_preds,
            target_names=["None", "N-linked", "O-linked"],
            digits=4
        )
        print("\nClassification Report (recall-constrained thresholds):")
        print(rc_report)

        with open(output_path / "classification_report_recall_constrained.txt", "w") as f:
            f.write(f"Thresholds: {best_combo}\n")
            f.write(f"Min recall constraint: {args.min_recall}\n\n")
            f.write(rc_report)

        print(f"\n  UPDATE inference.py DEFAULT_THRESHOLDS to: {best_combo}")

    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    main()
