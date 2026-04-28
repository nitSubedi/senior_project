from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, CheckConstraint, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(50), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    predictions = relationship("Prediction", back_populates="user")
    shared_with_me = relationship(
        "SharedPrediction",
        foreign_keys="SharedPrediction.shared_with_id",
        back_populates="shared_with_user"
    )


class Protein(Base):
    __tablename__ = "proteins"

    id = Column(Integer, primary_key=True, index=True)
    uniprot_id = Column(String(20), unique=True, index=True, nullable=True)
    sequence = Column(Text, nullable=False)
    organism = Column(String(255), nullable=True)
    protein_name = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    known_sites = relationship("KnownSite", back_populates="protein")
    predictions = relationship("Prediction", back_populates="protein")


class KnownSite(Base):
    __tablename__ = "known_sites"

    id = Column(Integer, primary_key=True, index=True)
    protein_id = Column(Integer, ForeignKey("proteins.id"), nullable=False)
    position = Column(Integer, nullable=False)
    site_type = Column(String(10), nullable=False)
    glycan_composition = Column(Text, nullable=True)
    source = Column(String(50), nullable=True)
    evidence_code = Column(String(20), nullable=True)

    __table_args__ = (
        CheckConstraint(site_type.in_(["N-linked", "O-linked"]), name="valid_site_type"),
    )

    protein = relationship("Protein", back_populates="known_sites")


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    protein_id = Column(Integer, ForeignKey("proteins.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    user_session = Column(String(64), nullable=True, index=True)
    name = Column(String(255), nullable=True)
    results = Column(JSONB, nullable=False)
    model_version = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    protein = relationship("Protein", back_populates="predictions")
    user = relationship("User", back_populates="predictions")
    shared_with = relationship("SharedPrediction", back_populates="prediction", cascade="all, delete-orphan")


class SharedPrediction(Base):
    __tablename__ = "shared_predictions"

    id = Column(Integer, primary_key=True, index=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id", ondelete="CASCADE"), nullable=False)
    shared_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    shared_with_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    can_edit = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    prediction = relationship("Prediction", back_populates="shared_with")
    shared_by_user = relationship("User", foreign_keys=[shared_by_id])
    shared_with_user = relationship("User", foreign_keys=[shared_with_id], back_populates="shared_with_me")
