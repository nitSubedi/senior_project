import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_db
from app.db.models import Protein, KnownSite, User
from app.models.schemas import ProteinSchema
from app.services.uniprot import fetch_protein_from_uniprot
from app.core.auth import get_current_user

router = APIRouter()


@router.get("/protein/{uniprot_id}", response_model=ProteinSchema)
async def get_protein(
    uniprot_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch protein info by UniProt ID. Retrieves from DB cache or UniProt API."""

    # Validate UniProt ID format
    if not re.match(r"^[A-Za-z0-9_-]{1,20}$", uniprot_id):
        raise HTTPException(status_code=422, detail="Invalid UniProt ID format")

    # Check database first
    result = await db.execute(
        select(Protein).where(Protein.uniprot_id == uniprot_id.upper())
    )
    protein = result.scalar_one_or_none()

    if protein:
        # Load known sites
        sites_result = await db.execute(
            select(KnownSite).where(KnownSite.protein_id == protein.id)
        )
        known_sites = sites_result.scalars().all()
        protein.known_sites = known_sites
        return protein

    # Fetch from UniProt API
    protein_data = await fetch_protein_from_uniprot(uniprot_id)

    if not protein_data:
        raise HTTPException(status_code=404, detail=f"Protein {uniprot_id} not found")

    # Store in database
    protein = Protein(
        uniprot_id=protein_data["uniprot_id"],
        sequence=protein_data["sequence"],
        protein_name=protein_data.get("protein_name"),
        organism=protein_data.get("organism")
    )
    db.add(protein)
    await db.flush()

    # Add known glycosylation sites
    for site in protein_data.get("glycosylation_sites", []):
        known_site = KnownSite(
            protein_id=protein.id,
            position=site["position"],
            site_type=site["site_type"],
            source="uniprot"
        )
        db.add(known_site)

    await db.commit()

    # Reload with sites
    result = await db.execute(
        select(Protein).where(Protein.id == protein.id)
    )
    protein = result.scalar_one()
    sites_result = await db.execute(
        select(KnownSite).where(KnownSite.protein_id == protein.id)
    )
    protein.known_sites = sites_result.scalars().all()

    return protein
