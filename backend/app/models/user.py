from sqlalchemy import Boolean, Column, DateTime, Integer, String, false, true
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.connection import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone_number = Column(String(30), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )
    is_admin = Column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    email_alerts_enabled = Column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )
    last_active_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    vehicles = relationship(
        "Vehicle",
        back_populates="owner",
        cascade="all, delete-orphan",
    )
