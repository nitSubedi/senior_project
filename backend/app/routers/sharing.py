"""
Sharing router for prediction job sharing between users.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.db.models import User, Prediction, SharedPrediction, Protein
from app.models.schemas import (
    ShareRequest,
    PredictionResponse,
    SitePrediction,
    UserResponse,
)
from app.core.auth import get_current_user

router = APIRouter()


@router.post("/share", status_code=status.HTTP_201_CREATED)
async def share_prediction(
    share_request: ShareRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Share a prediction with another user."""
    # Verify prediction exists and belongs to current user
    result = await db.execute(
        select(Prediction).where(Prediction.id == share_request.prediction_id)
    )
    prediction = result.scalar_one_or_none()

    if not prediction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prediction not found"
        )

    if prediction.user_id != current_user.id:
        # Check if user has reshare permission
        reshare_check = await db.execute(
            select(SharedPrediction).where(
                and_(
                    SharedPrediction.prediction_id == share_request.prediction_id,
                    SharedPrediction.shared_with_id == current_user.id,
                    SharedPrediction.can_edit == True,
                )
            )
        )
        if not reshare_check.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to share this prediction"
            )

    # Find user to share with
    result = await db.execute(
        select(User).where(User.email == share_request.share_with_email)
    )
    share_with_user = result.scalar_one_or_none()

    if not share_with_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    if share_with_user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot share with yourself"
        )

    # Check if already shared
    result = await db.execute(
        select(SharedPrediction).where(
            and_(
                SharedPrediction.prediction_id == share_request.prediction_id,
                SharedPrediction.shared_with_id == share_with_user.id
            )
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Already shared with this user"
        )

    # Create share record
    shared = SharedPrediction(
        prediction_id=share_request.prediction_id,
        shared_by_id=current_user.id,
        shared_with_id=share_with_user.id,
        can_edit=share_request.can_edit,
    )
    db.add(shared)
    await db.commit()

    return {
        "message": f"Prediction shared with {share_with_user.username}",
        "shared_with": share_with_user.email
    }


@router.delete("/share/{prediction_id}/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unshare_prediction(
    prediction_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Remove sharing for a prediction."""
    result = await db.execute(
        select(SharedPrediction).where(
            and_(
                SharedPrediction.prediction_id == prediction_id,
                SharedPrediction.shared_with_id == user_id,
                SharedPrediction.shared_by_id == current_user.id
            )
        )
    )
    shared = result.scalar_one_or_none()

    if not shared:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Share not found"
        )

    await db.delete(shared)
    await db.commit()


@router.get("/shared-with-me", response_model=list[dict])
async def get_shared_with_me(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get predictions shared with the current user."""
    result = await db.execute(
        select(SharedPrediction)
        .options(
            selectinload(SharedPrediction.prediction).selectinload(Prediction.protein),
            selectinload(SharedPrediction.shared_by_user)
        )
        .where(SharedPrediction.shared_with_id == current_user.id)
        .order_by(SharedPrediction.created_at.desc())
    )
    shared_predictions = result.scalars().all()

    results = []
    for sp in shared_predictions:
        results.append({
            "share_id": sp.id,
            "prediction_id": sp.prediction_id,
            "can_edit": sp.can_edit,
            "shared_at": sp.created_at,
            "shared_by": {
                "id": sp.shared_by_user.id,
                "username": sp.shared_by_user.username,
                "email": sp.shared_by_user.email
            },
            "protein_length": len(sp.prediction.protein.sequence) if sp.prediction.protein else 0,
            "model_version": sp.prediction.model_version
        })

    return results


@router.get("/my-shares", response_model=list[dict])
async def get_my_shares(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get predictions the current user has shared with others."""
    result = await db.execute(
        select(SharedPrediction)
        .options(
            selectinload(SharedPrediction.prediction).selectinload(Prediction.protein),
            selectinload(SharedPrediction.shared_with_user)
        )
        .where(SharedPrediction.shared_by_id == current_user.id)
        .order_by(SharedPrediction.created_at.desc())
    )
    shared_predictions = result.scalars().all()

    results = []
    for sp in shared_predictions:
        results.append({
            "share_id": sp.id,
            "prediction_id": sp.prediction_id,
            "can_edit": sp.can_edit,
            "shared_at": sp.created_at,
            "shared_with": {
                "id": sp.shared_with_user.id,
                "username": sp.shared_with_user.username,
                "email": sp.shared_with_user.email
            },
            "protein_length": len(sp.prediction.protein.sequence) if sp.prediction.protein else 0,
        })

    return results


@router.get("/prediction/{prediction_id}/shares", response_model=list[dict])
async def get_prediction_shares(
    prediction_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all users a specific prediction is shared with."""
    # Verify ownership
    result = await db.execute(
        select(Prediction).where(Prediction.id == prediction_id)
    )
    prediction = result.scalar_one_or_none()

    if not prediction:
        raise HTTPException(status_code=404, detail="Prediction not found")

    if prediction.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your prediction")

    result = await db.execute(
        select(SharedPrediction)
        .options(selectinload(SharedPrediction.shared_with_user))
        .where(SharedPrediction.prediction_id == prediction_id)
    )
    shares = result.scalars().all()

    return [
        {
            "share_id": s.id,
            "user_id": s.shared_with_user.id,
            "username": s.shared_with_user.username,
            "email": s.shared_with_user.email,
            "can_edit": s.can_edit,
            "shared_at": s.created_at
        }
        for s in shares
    ]
