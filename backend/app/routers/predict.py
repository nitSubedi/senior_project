from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload
from typing import Optional

from app.db.database import get_db
from app.db.models import Protein, Prediction, User, SharedPrediction
from app.models.schemas import PredictionRequest, PredictionResponse, SitePrediction, StructureRequest, StructureResponse
from app.services.inference import GlycoPredictor, ModelNotAvailableError
from app.services.esmfold import predict_structure
from app.core.auth import get_current_user, get_current_user_optional
from app.core.config import get_settings
from app.core.limiter import limiter

router = APIRouter()

# Initialize predictor (loads model on startup)
settings = get_settings()
predictor = GlycoPredictor(model_path=settings.model_path)


@router.post("/predict", response_model=PredictionResponse)
@limiter.limit("10/minute")
async def predict_glycosylation(
    request: Request,
    pred_request: PredictionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """Predict glycosylation sites for a protein sequence."""

    # Validate sequence (only standard amino acids)
    valid_aa = set("ACDEFGHIKLMNPQRSTVWY")
    sequence = pred_request.sequence.upper().strip()

    if not all(aa in valid_aa for aa in sequence):
        invalid = [aa for aa in sequence if aa not in valid_aa]
        raise HTTPException(
            status_code=400,
            detail=f"Invalid amino acids in sequence: {set(invalid)}"
        )

    # Check cache: if user is logged in and has predicted this sequence before
    if current_user:
        result = await db.execute(
            select(Prediction)
            .join(Protein)
            .where(
                and_(
                    Protein.sequence == sequence,
                    Prediction.user_id == current_user.id
                )
            )
            .order_by(Prediction.created_at.desc())
            .limit(1)
        )
        cached = result.scalar_one_or_none()
        if cached:
            return PredictionResponse(
                prediction_id=cached.id,
                protein_length=len(sequence),
                predictions=[SitePrediction(**p) for p in cached.results],
                model_version=cached.model_version or "unknown",
                name=cached.name,
                sequence=sequence
            )

    # Run prediction (async with GPU lock for concurrency safety)
    try:
        predictions = await predictor.predict_async(sequence)
    except ModelNotAvailableError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "model_not_available",
                "message": str(e),
                "title": "Model Training in Progress"
            }
        )

    # Anonymous predictions are ephemeral — no DB storage
    if not current_user:
        return PredictionResponse(
            prediction_id=None,
            protein_length=len(sequence),
            predictions=predictions,
            model_version=predictor.model_version,
            name=pred_request.name,
            sequence=sequence,
        )

    # Store in database for authenticated users
    protein = Protein(sequence=sequence)
    db.add(protein)
    await db.flush()

    prediction_record = Prediction(
        protein_id=protein.id,
        user_id=current_user.id,
        name=pred_request.name,
        results=[p.model_dump() for p in predictions],
        model_version=predictor.model_version,
    )
    db.add(prediction_record)
    await db.commit()

    return PredictionResponse(
        prediction_id=prediction_record.id,
        protein_length=len(sequence),
        predictions=predictions,
        model_version=predictor.model_version,
        name=pred_request.name,
        sequence=sequence,
    )


@router.get("/predictions/{prediction_id}", response_model=PredictionResponse)
async def get_prediction(
    prediction_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Retrieve a saved prediction by ID (requires auth)."""

    result = await db.execute(
        select(Prediction, Protein)
        .join(Protein)
        .where(Prediction.id == prediction_id)
    )
    row = result.first()

    if not row:
        raise HTTPException(status_code=404, detail="Prediction not found")

    prediction, protein = row

    # Check access: owner or shared with user
    has_access = False

    if prediction.user_id == current_user.id:
        has_access = True
    else:
        # Check if shared with current user
        share_result = await db.execute(
            select(SharedPrediction).where(
                and_(
                    SharedPrediction.prediction_id == prediction_id,
                    SharedPrediction.shared_with_id == current_user.id
                )
            )
        )
        if share_result.scalar_one_or_none():
            has_access = True

    if not has_access:
        raise HTTPException(status_code=403, detail="Access denied")

    return PredictionResponse(
        prediction_id=prediction.id,
        protein_length=len(protein.sequence),
        predictions=[SitePrediction(**p) for p in prediction.results],
        model_version=prediction.model_version or "unknown",
        name=prediction.name,
        sequence=protein.sequence
    )


@router.get("/my-predictions", response_model=list[dict])
async def get_my_predictions(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all predictions for the current user."""

    result = await db.execute(
        select(Prediction)
        .options(selectinload(Prediction.protein))
        .where(Prediction.user_id == current_user.id)
        .order_by(Prediction.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    predictions = result.scalars().all()

    return [
        {
            "prediction_id": p.id,
            "name": p.name,
            "protein_length": len(p.protein.sequence) if p.protein else 0,
            "site_count": len(p.results),
            "model_version": p.model_version,
            "created_at": p.created_at,
            "sequence_preview": p.protein.sequence[:50] + "..." if p.protein and len(p.protein.sequence) > 50 else (p.protein.sequence if p.protein else "")
        }
        for p in predictions
    ]


@router.delete("/predictions/{prediction_id}", status_code=204)
async def delete_prediction(
    prediction_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a prediction."""

    result = await db.execute(
        select(Prediction).where(Prediction.id == prediction_id)
    )
    prediction = result.scalar_one_or_none()

    if not prediction:
        raise HTTPException(status_code=404, detail="Prediction not found")

    if prediction.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your prediction")

    await db.delete(prediction)
    await db.commit()


@router.post("/predict/structure", response_model=StructureResponse)
@limiter.limit("5/minute")
async def predict_protein_structure(request: Request, structure_request: StructureRequest):
    """Predict 3D protein structure using ESMFold external API."""
    pdb_data, error = await predict_structure(structure_request.sequence.upper().strip())
    return StructureResponse(pdb_data=pdb_data, error=error)


@router.get("/model/status")
async def get_model_status():
    """Get the current status of the prediction model."""
    return {
        "available": predictor.is_available,
        "version": predictor.model_version,
        "message": "Model is ready for predictions" if predictor.is_available
                   else "Model is currently being trained. Please check back soon.",
        "vram": predictor.vram_status
    }
