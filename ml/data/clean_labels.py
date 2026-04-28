"""
Clean non-classical glycosylation labels from train/val/test CSVs.

Problem: UniProt's download_uniprot.py classified C-mannosylation (on W),
hydroxylysine O-linked (on K), and other non-standard modifications as
N-linked or O-linked based on description matching or residue guessing.
This contaminates ~6% of labels.

Valid residues:
    N-linked (label=1): N only
    O-linked (label=2): S, T only

Usage:
    python clean_labels.py --input-dir ./splits --dry-run
    python clean_labels.py --input-dir ./splits
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd


VALID_RESIDUES = {
    "1": {"N"},        # N-linked: only Asparagine
    "2": {"S", "T"},   # O-linked: only Serine, Threonine
}


def clean_label_string(sequence: str, labels: str) -> tuple:
    """Walk sequence+labels, zero out non-classical sites.

    Returns:
        cleaned_labels: corrected label string
        stats: dict mapping (label, residue) -> count of removed sites
    """
    cleaned = list(labels)
    stats = defaultdict(int)

    for i, (aa, lbl) in enumerate(zip(sequence, labels)):
        if lbl == "0":
            continue
        aa = aa.upper()
        valid = VALID_RESIDUES.get(lbl)
        if valid and aa not in valid:
            cleaned[i] = "0"
            label_name = "N-linked" if lbl == "1" else "O-linked"
            stats[(label_name, aa)] += 1

    return "".join(cleaned), dict(stats)


def clean_split(df: pd.DataFrame, split_name: str) -> tuple:
    """Clean all rows in a split DataFrame.

    Returns:
        df: modified DataFrame (label strings cleaned, site counts recalculated)
        total_stats: aggregated removal stats
        proteins_zeroed: list of accessions that lost all sites
    """
    total_stats = defaultdict(int)
    proteins_zeroed = []

    for idx, row in df.iterrows():
        cleaned_labels, stats = clean_label_string(row["sequence"], row["labels"])

        if stats:
            df.at[idx, "labels"] = cleaned_labels

            # Recalculate site counts from cleaned labels
            n_sites = cleaned_labels.count("1")
            o_sites = cleaned_labels.count("2")
            df.at[idx, "n_linked_sites"] = n_sites
            df.at[idx, "o_linked_sites"] = o_sites
            df.at[idx, "total_sites"] = n_sites + o_sites

            if n_sites + o_sites == 0:
                proteins_zeroed.append(row["accession"])

            for key, count in stats.items():
                total_stats[key] += count

    removed = sum(total_stats.values())
    print(f"\n  [{split_name}] Removed {removed} contaminated labels:")
    for (label_name, residue), count in sorted(total_stats.items()):
        print(f"    {label_name} on {residue}: {count}")
    if proteins_zeroed:
        print(f"    Proteins that lost all sites (now negatives): {proteins_zeroed}")

    return df, dict(total_stats), proteins_zeroed


def regenerate_stats(output_dir: Path, train_df, val_df, test_df):
    """Regenerate stats.json from cleaned DataFrames."""
    all_df = pd.concat([train_df, val_df, test_df])
    stats = {
        "total_proteins": len(all_df),
        "train_proteins": len(train_df),
        "val_proteins": len(val_df),
        "test_proteins": len(test_df),
        "total_n_linked_sites": int(all_df["n_linked_sites"].sum()),
        "total_o_linked_sites": int(all_df["o_linked_sites"].sum()),
        "avg_sequence_length": float(all_df["length"].mean()),
        "avg_sites_per_protein": float(all_df["total_sites"].mean()),
        "cleaned": True,
    }
    with open(output_dir / "stats.json", "w") as f:
        json.dump(stats, f, indent=2)
    print(f"\n  Regenerated stats.json")
    return stats


def main():
    parser = argparse.ArgumentParser(
        description="Clean non-classical glycosylation labels from split CSVs"
    )
    parser.add_argument("--input-dir", type=str, default="./splits",
                        help="Directory containing train.csv, val.csv, test.csv")
    parser.add_argument("--output-dir", type=str, default=None,
                        help="Output directory (defaults to overwriting input-dir)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview changes without writing files")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir) if args.output_dir else input_dir

    if args.dry_run:
        print("=== DRY RUN — no files will be modified ===\n")

    splits = {}
    grand_total = defaultdict(int)
    all_zeroed = []

    for split_name in ("train", "val", "test"):
        csv_path = input_dir / f"{split_name}.csv"
        if not csv_path.exists():
            print(f"  WARNING: {csv_path} not found, skipping")
            continue

        df = pd.read_csv(csv_path)

        # Ensure labels column is string type
        df["labels"] = df["labels"].astype(str)

        # Count original sites
        orig_n = int(df["n_linked_sites"].sum())
        orig_o = int(df["o_linked_sites"].sum())
        print(f"  {split_name}: {len(df)} proteins, {orig_n} N-linked, {orig_o} O-linked sites")

        df, stats, zeroed = clean_split(df, split_name)
        splits[split_name] = df
        all_zeroed.extend(zeroed)
        for key, count in stats.items():
            grand_total[key] += count

        # Show cleaned counts
        new_n = int(df["n_linked_sites"].sum())
        new_o = int(df["o_linked_sites"].sum())
        print(f"  {split_name} after cleaning: {new_n} N-linked, {new_o} O-linked sites")

    # Grand total summary
    total_removed = sum(grand_total.values())
    print(f"\n{'='*60}")
    print(f"TOTAL CONTAMINATED LABELS REMOVED: {total_removed}")
    for (label_name, residue), count in sorted(grand_total.items()):
        print(f"  {label_name} on {residue}: {count}")
    if all_zeroed:
        print(f"\nProteins that became negatives: {len(all_zeroed)}")
        for acc in all_zeroed:
            print(f"  {acc}")

    if args.dry_run:
        print(f"\n=== DRY RUN COMPLETE — no files written ===")
        return

    # Write cleaned CSVs
    output_dir.mkdir(parents=True, exist_ok=True)
    for split_name, df in splits.items():
        out_path = output_dir / f"{split_name}.csv"
        df.to_csv(out_path, index=False)
        print(f"  Wrote {out_path}")

    # Regenerate stats.json
    regenerate_stats(output_dir, splits["train"], splits["val"], splits["test"])

    print(f"\nDone. Cleaned CSVs written to {output_dir}")


if __name__ == "__main__":
    main()
