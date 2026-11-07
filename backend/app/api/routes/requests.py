import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.patients import get_caller_hospital
from app.database import get_db
from app.schemas.request import MatchOut, MatchStatusIn, RequestIn, RequestOut
from app.services.request_service import (
    DonorNotEligible,
    InvalidStatusChange,
    MatchBelongsToOtherHospital,
    MatchNotFound,
    PatientBelongsToOtherHospital,
    PatientNotFound,
    RequestBelongsToOtherHospital,
    RequestNotFound,
    RequestClosed,
    RequestNotOpen,
    cancel_request,
    change_match_status,
    create_request,
    get_match_for_hospital,
    list_requests,
)

router = APIRouter(tags=["requests"])


@router.post("/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request_route(
    body: RequestIn,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    try:
        return create_request(db, hospital_id, body)
    except PatientNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")
    except PatientBelongsToOtherHospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )


@router.get("/requests", response_model=list[RequestOut])
def list_requests_route(
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    return list_requests(db, hospital_id)


@router.post("/requests/{request_id}/cancel", response_model=RequestOut)
def cancel_request_route(
    request_id: uuid.UUID,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    try:
        return cancel_request(db, request_id, hospital_id)
    except RequestNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    except RequestBelongsToOtherHospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found",
        )
    except RequestNotOpen as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))


@router.patch("/matches/{match_id}", response_model=MatchOut)
def update_match_status(
    match_id: uuid.UUID,
    body: MatchStatusIn,
    hospital_id: uuid.UUID = Depends(get_caller_hospital),
    db: Session = Depends(get_db),
):
    try:
        match = get_match_for_hospital(db, match_id, hospital_id)
        return change_match_status(db, match, body.status)
    except MatchNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    except MatchBelongsToOtherHospital:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Match not found",
        )
    except RequestClosed as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    except DonorNotEligible as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    except InvalidStatusChange as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
