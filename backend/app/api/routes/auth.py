from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.services.auth_service import (
    SUSPENDED_MESSAGE,
    AccountSuspended,
    authenticate_user,
    issue_tokens,
    refresh,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login_route(body: LoginRequest, db: Session = Depends(get_db)):
    try:
        user = authenticate_user(db, phone=body.phone, password=body.password)
    except AccountSuspended:
        # Right password, so the user is told why they cannot sign in.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SUSPENDED_MESSAGE)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone or password",
        )
    access_token, refresh_token = issue_tokens(user)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh_route(body: RefreshRequest, db: Session = Depends(get_db)):
    try:
        tokens = refresh(db, body.refresh_token)
    except AccountSuspended:
        # 401, like any other refresh that fails, so clients end the session.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=SUSPENDED_MESSAGE)
    if tokens is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )
    access_token, refresh_token = tokens
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)
