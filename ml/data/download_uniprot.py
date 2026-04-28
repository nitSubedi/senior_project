"""
Download and preprocess glycosylation data from UniProt.

This script:
1. Downloads reviewed proteins with glycosylation annotations from UniProt
2. Extracts sequences and glycosylation site positions
3. Creates labeled datasets for training
4. Splits into train/val/test sets (by sequence similarity clustering)

Usage:
    python download_uniprot.py --output ./splits
"""

import argparse
import gzip
import json
import os
import re
import time
from pathlib import Path
from collections import defaultdict

import requests
import pandas as pd
import numpy as np
from tqdm import tqdm


UNIPROT_API = "https://rest.uniprot.org"

# Query for proteins with glycosylation annotations (reviewed/SwissProt only)
QUERY_N_LINKED = "(ft_carbohyd:n-linked) AND (reviewed:true)"
QUERY_O_LINKED = "(ft_carbohyd:o-linked) AND (reviewed:true)"


def fetch_uniprot_batch(query: str, size: int = 500, max_results: int = None) -> list:
    """
    Fetch proteins from UniProt API with pagination.
    """
    results = []
    url = f"{UNIPROT_API}/uniprotkb/search"

    params = {
        "query": query,
        "format": "json",
        "size": size,
        "fields": "accession,sequence,ft_carbohyd,organism_name,protein_name"
    }

    while url:
        print(f"Fetching batch... ({len(results)} proteins so far)")

        response = requests.get(url, params=params)
        response.raise_for_status()

        data = response.json()
        results.extend(data.get("results", []))

        if max_results and len(results) >= max_results:
            results = results[:max_results]
            break

        # Get next page URL from Link header
        link_header = response.headers.get("Link", "")
        url = None
        params = None  # Next page URL includes all params

        if 'rel="next"' in link_header:
            # Parse Link header: <url>; rel="next", <url>; rel="prev"
            for part in link_header.split(", "):
                if 'rel="next"' in part:
                    # Extract URL between < and >
                    match = re.search(r'<([^>]+)>', part)
                    if match:
                        url = match.group(1)
                    break

        time.sleep(0.5)  # Rate limiting

    return results


def parse_glycosylation_features(protein: dict) -> list:
    """
    Extract glycosylation site annotations from UniProt protein entry.
    """
    sites = []
    sequence = protein.get("sequence", {}).get("value", "")

    features = protein.get("features", [])

    for feat in features:
        if feat.get("type") != "Glycosylation":
            continue

        location = feat.get("location", {})
        start = location.get("start", {}).get("value")
        end = location.get("end", {}).get("value")

        if start is None:
            continue

        # Determine site type
        description = feat.get("description", "").lower()
        if "n-linked" in description:
            site_type = "N-linked"
        elif "o-linked" in description:
            site_type = "O-linked"
        else:
            # Skip non-N/O types (C-mannosylation, etc.)
            continue

        sites.append({
            "position": start,
            "site_type": site_type,
            "residue": sequence[start - 1] if start <= len(sequence) else "?"
        })

    return sites


VALID_RESIDUES = {"N-linked": {"N"}, "O-linked": {"S", "T"}}


def create_labels(sequence: str, sites: list) -> str:
    """
    Create per-residue label string.

    Labels:
        0 = no glycosylation site
        1 = N-linked glycosylation
        2 = O-linked glycosylation

    Residue validation: N-linked only on N, O-linked only on S/T.
    Sites on non-classical residues are skipped with a warning.
    """
    labels = ["0"] * len(sequence)

    for site in sites:
        pos = site["position"] - 1  # Convert to 0-indexed
        if 0 <= pos < len(sequence):
            site_type = site["site_type"]
            residue = sequence[pos].upper()

            # Validate residue before assigning label
            valid = VALID_RESIDUES.get(site_type)
            if valid and residue not in valid:
                print(f"  WARNING: Skipping {site_type} site on {residue} "
                      f"(pos {site['position']})")
                continue

            if site_type == "N-linked":
                labels[pos] = "1"
            else:
                labels[pos] = "2"

    return "".join(labels)


def split_by_random(df: pd.DataFrame, train_ratio=0.8, val_ratio=0.1, seed=42):
    """
    Simple random split (for initial testing).

    For production, should use sequence similarity clustering to avoid data leakage.
    """
    n = len(df)
    rng = np.random.RandomState(seed)
    indices = rng.permutation(n)

    train_end = int(n * train_ratio)
    val_end = int(n * (train_ratio + val_ratio))

    train_idx = indices[:train_end]
    val_idx = indices[train_end:val_end]
    test_idx = indices[val_end:]

    return df.iloc[train_idx], df.iloc[val_idx], df.iloc[test_idx]


def main():
    parser = argparse.ArgumentParser(description="Download UniProt glycosylation data")
    parser.add_argument("--output", type=str, default="./splits", help="Output directory")
    parser.add_argument("--max-proteins", type=int, default=None, help="Max proteins to download (for testing)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducible splits")
    args = parser.parse_args()

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Download N-linked glycoproteins
    print("Downloading N-linked glycoproteins...")
    n_linked_proteins = fetch_uniprot_batch(
        QUERY_N_LINKED,
        max_results=args.max_proteins
    )
    print(f"Downloaded {len(n_linked_proteins)} N-linked glycoproteins")

    # Download O-linked glycoproteins
    print("\nDownloading O-linked glycoproteins...")
    o_linked_proteins = fetch_uniprot_batch(
        QUERY_O_LINKED,
        max_results=args.max_proteins
    )
    print(f"Downloaded {len(o_linked_proteins)} O-linked glycoproteins")

    # Combine and deduplicate by accession
    all_proteins = {}
    for p in n_linked_proteins + o_linked_proteins:
        accession = p.get("primaryAccession")
        if accession:
            if accession in all_proteins:
                # Merge features
                existing_features = all_proteins[accession].get("features", [])
                new_features = p.get("features", [])
                all_proteins[accession]["features"] = existing_features + new_features
            else:
                all_proteins[accession] = p

    print(f"\nTotal unique proteins: {len(all_proteins)}")

    # Process proteins
    print("\nProcessing proteins...")
    records = []

    for accession, protein in tqdm(all_proteins.items()):
        sequence = protein.get("sequence", {}).get("value", "")
        if not sequence or len(sequence) < 50:
            continue

        sites = parse_glycosylation_features(protein)
        if not sites:
            continue

        labels = create_labels(sequence, sites)

        # Count site types
        n_sites = sum(1 for s in sites if s["site_type"] == "N-linked")
        o_sites = sum(1 for s in sites if s["site_type"] == "O-linked")

        records.append({
            "accession": accession,
            "sequence": sequence,
            "labels": labels,
            "length": len(sequence),
            "n_linked_sites": n_sites,
            "o_linked_sites": o_sites,
            "total_sites": n_sites + o_sites
        })

    df = pd.DataFrame(records)
    print(f"\nProcessed {len(df)} proteins with glycosylation sites")
    print(f"Total N-linked sites: {df['n_linked_sites'].sum()}")
    print(f"Total O-linked sites: {df['o_linked_sites'].sum()}")

    # Split data
    print("\nSplitting data...")
    train_df, val_df, test_df = split_by_random(df, seed=args.seed)

    print(f"Train: {len(train_df)} proteins")
    print(f"Val: {len(val_df)} proteins")
    print(f"Test: {len(test_df)} proteins")

    # Save splits
    train_df.to_csv(output_dir / "train.csv", index=False)
    val_df.to_csv(output_dir / "val.csv", index=False)
    test_df.to_csv(output_dir / "test.csv", index=False)

    # Save summary stats
    stats = {
        "total_proteins": len(df),
        "train_proteins": len(train_df),
        "val_proteins": len(val_df),
        "test_proteins": len(test_df),
        "total_n_linked_sites": int(df["n_linked_sites"].sum()),
        "total_o_linked_sites": int(df["o_linked_sites"].sum()),
        "avg_sequence_length": float(df["length"].mean()),
        "avg_sites_per_protein": float(df["total_sites"].mean())
    }

    with open(output_dir / "stats.json", "w") as f:
        json.dump(stats, f, indent=2)

    print(f"\nData saved to {output_dir}")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
