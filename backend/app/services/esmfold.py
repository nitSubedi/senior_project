"""
ESMFold external API client.

Calls Meta's ESMFold API to predict 3D protein structure from sequence.
Runs on Meta's servers — no local VRAM used.
"""

import httpx
from typing import Optional

ESMFOLD_URL = "https://api.esmatlas.com/foldSequence/v1/pdb/"
MAX_RESIDUES = 400
# Explicit per-phase timeouts so total never exceeds nginx's 180s proxy_read_timeout
TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


VALID_AA = set("ACDEFGHIKLMNPQRSTVWY")


async def predict_structure(sequence: str) -> tuple[Optional[str], Optional[str]]:
    """
    Call ESMFold API to get PDB structure for a protein sequence.

    Returns (pdb_data, error). One will be None.
    """
    sequence = sequence.strip().upper()

    if not sequence:
        return None, "Empty sequence"

    if not all(aa in VALID_AA for aa in sequence):
        return None, "Sequence contains invalid amino acid characters"

    if len(sequence) > MAX_RESIDUES:
        return None, f"Sequence too long for ESMFold ({len(sequence)} > {MAX_RESIDUES} residues)"

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(
                ESMFOLD_URL,
                content=sequence,
                headers={"Content-Type": "text/plain"},
            )

        if response.status_code == 200:
            pdb_text = response.text
            if pdb_text and "ATOM" in pdb_text:
                return pdb_text, None
            return None, "ESMFold returned invalid PDB data"

        return None, f"ESMFold API error: {response.status_code}"

    except httpx.TimeoutException:
        return None, "ESMFold API timed out (structure prediction can take up to 2 minutes)"
    except Exception as e:
        return None, f"ESMFold API request failed: {str(e)}"
