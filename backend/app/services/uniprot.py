"""
UniProt API client for fetching protein data.
"""

import httpx
from typing import Optional


UNIPROT_API_BASE = "https://rest.uniprot.org/uniprotkb"


async def fetch_protein_from_uniprot(uniprot_id: str) -> Optional[dict]:
    """
    Fetch protein data from UniProt REST API.

    Returns dict with:
        - uniprot_id
        - sequence
        - protein_name
        - organism
        - glycosylation_sites (list of known sites)
    """

    url = f"{UNIPROT_API_BASE}/{uniprot_id.upper()}.json"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, timeout=30.0)
            response.raise_for_status()
        except httpx.HTTPStatusError:
            return None
        except httpx.RequestError:
            return None

        data = response.json()

    # Extract sequence
    sequence = data.get("sequence", {}).get("value", "")
    if not sequence:
        return None

    # Extract protein name
    protein_name = None
    if "proteinDescription" in data:
        rec_name = data["proteinDescription"].get("recommendedName", {})
        if "fullName" in rec_name:
            protein_name = rec_name["fullName"].get("value")

    # Extract organism
    organism = None
    if "organism" in data:
        organism = data["organism"].get("scientificName")

    # Extract glycosylation sites from features
    glycosylation_sites = []
    for feature in data.get("features", []):
        if feature.get("type") == "Glycosylation":
            location = feature.get("location", {})
            start = location.get("start", {}).get("value")

            if start:
                # Determine site type from description
                description = feature.get("description", "").lower()
                if "n-linked" in description:
                    site_type = "N-linked"
                elif "o-linked" in description:
                    site_type = "O-linked"
                else:
                    # Default based on residue
                    residue = sequence[start - 1] if start <= len(sequence) else ""
                    site_type = "N-linked" if residue == "N" else "O-linked"

                glycosylation_sites.append({
                    "position": start,
                    "site_type": site_type,
                    "description": feature.get("description")
                })

    return {
        "uniprot_id": uniprot_id.upper(),
        "sequence": sequence,
        "protein_name": protein_name,
        "organism": organism,
        "glycosylation_sites": glycosylation_sites
    }
