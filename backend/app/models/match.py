import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.models.enums import RequestStatus


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("blood_requests.id", ondelete="CASCADE"), index=True
    )
    donor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("donors.id", ondelete="CASCADE"), index=True
    )
    score: Mapped[float] = mapped_column(Float)
    distance_km: Mapped[float] = mapped_column(Float)
    status: Mapped[RequestStatus] = mapped_column(
        SAEnum(RequestStatus, name="match_status"),
        default=RequestStatus.SUGGESTED,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    request: Mapped[BloodRequest] = relationship()
    donor: Mapped[Donor] = relationship()