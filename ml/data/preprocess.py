"""
Preprocessing utilities for glycosylation data.

Additional preprocessing steps:
- Sequence length filtering
- Redundancy removal (CD-HIT clustering)
- Negative sample augmentation
- Data augmentation (optional)
"""

import argparse
from pathlib import Path
import subprocess
import tempfile

import pandas as pd
import numpy as np
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord


def filter_by_length(df: pd.DataFrame, min_len: int = 50, max_len: int = 2000) -> pd.DataFrame:
    """Filter sequences by length."""
    mask = (df["length"] >= min_len) & (df["length"] <= max_len)
    return df[mask].copy()


def write_fasta(df: pd.DataFrame, output_path: Path):
    """Write sequences to FASTA file."""
    records = []
    for _, row in df.iterrows():
        record = SeqRecord(
            Seq(row["sequence"]),
            id=row["accession"],
            description=""
        )
        records.append(record)

    with open(output_path, "w") as f:
        SeqIO.write(records, f, "fasta")


def cluster_sequences(fasta_path: Path, output_path: Path, identity: float = 0.3):
    """
    Cluster sequences using CD-HIT to remove redundancy.

    Requires CD-HIT to be installed: conda install -c bioconda cd-hit
    """
    cmd = [
        "cd-hit",
        "-i", str(fasta_path),
        "-o", str(output_path),
        "-c", str(identity),
        "-n", "2" if identity < 0.5 else "3",
        "-M", "0",  # Unlimited memory
        "-T", "4"   # 4 threads
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"CD-HIT clustering failed: {e}")
        print("Install with: conda install -c bioconda cd-hit")
        return False


def get_cluster_representatives(cluster_file: Path) -> set:
    """Parse CD-HIT cluster file to get representative sequences."""
    representatives = set()

    with open(cluster_file) as f:
        for line in f:
            if line.startswith(">"):
                continue
            if "*" in line:  # Representative sequence
                # Extract accession from line like "0	1234aa, >P12345... *"
                match = line.split(">")[1].split("...")[0]
                representatives.add(match)

    return representatives


def add_negative_samples(df: pd.DataFrame, n_per_protein: int = 5) -> pd.DataFrame:
    """
    Add negative samples (proteins without glycosylation sites).

    These are synthetically created by taking proteins and removing
    all glycosylation annotations (useful for training a balanced model).
    """
    negative_samples = []

    for _, row in df.sample(min(len(df), 1000)).iterrows():
        # Create version with no sites
        negative_samples.append({
            "accession": row["accession"] + "_neg",
            "sequence": row["sequence"],
            "labels": "0" * len(row["sequence"]),
            "length": row["length"],
            "n_linked_sites": 0,
            "o_linked_sites": 0,
            "total_sites": 0
        })

    neg_df = pd.DataFrame(negative_samples)
    return pd.concat([df, neg_df], ignore_index=True)


def balance_classes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Balance dataset by undersampling majority class.
    """
    # Separate proteins by predominant site type
    n_heavy = df[df["n_linked_sites"] > df["o_linked_sites"]]
    o_heavy = df[df["o_linked_sites"] > df["n_linked_sites"]]
    both = df[df["n_linked_sites"] == df["o_linked_sites"]]

    # Undersample majority
    min_count = min(len(n_heavy), len(o_heavy))

    if len(n_heavy) > min_count:
        n_heavy = n_heavy.sample(min_count)
    if len(o_heavy) > min_count:
        o_heavy = o_heavy.sample(min_count)

    return pd.concat([n_heavy, o_heavy, both], ignore_index=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=str, required=True, help="Input CSV file")
    parser.add_argument("--output", type=str, required=True, help="Output CSV file")
    parser.add_argument("--min-length", type=int, default=50)
    parser.add_argument("--max-length", type=int, default=2000)
    parser.add_argument("--cluster", action="store_true", help="Remove redundant sequences")
    parser.add_argument("--cluster-identity", type=float, default=0.3)
    parser.add_argument("--balance", action="store_true", help="Balance N/O-linked classes")
    args = parser.parse_args()

    # Load data
    df = pd.read_csv(args.input)
    print(f"Loaded {len(df)} proteins")

    # Filter by length
    df = filter_by_length(df, args.min_length, args.max_length)
    print(f"After length filtering: {len(df)} proteins")

    # Cluster sequences
    if args.cluster:
        with tempfile.TemporaryDirectory() as tmpdir:
            fasta_path = Path(tmpdir) / "sequences.fasta"
            cluster_path = Path(tmpdir) / "clustered"

            write_fasta(df, fasta_path)

            if cluster_sequences(fasta_path, cluster_path, args.cluster_identity):
                reps = get_cluster_representatives(Path(str(cluster_path) + ".clstr"))
                df = df[df["accession"].isin(reps)]
                print(f"After clustering: {len(df)} proteins")

    # Balance classes
    if args.balance:
        df = balance_classes(df)
        print(f"After balancing: {len(df)} proteins")

    # Save
    df.to_csv(args.output, index=False)
    print(f"Saved to {args.output}")


if __name__ == "__main__":
    main()
