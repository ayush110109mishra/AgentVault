from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.database.models import AuditLog, User
from app.database.session import get_db
from app.schemas.auth import Token, UserCreate, UserLogin
from main import limiter

router = APIRouter()


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> Token:
    """Register a new user and return an access token."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    db.add(
        AuditLog(
            user_id=user.id,
            action="user.register",
            resource_type="user",
            resource_id=str(user.id),
            request_id=request_id,
            detail=f"Registered user {user.email}",
        )
    )
    db.commit()

    token = create_access_token(subject=str(user.id))
    return Token(access_token=token, token_type="bearer")


@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
def login(
    payload: UserLogin,
    request: Request,
    db: Session = Depends(get_db),
) -> Token:
    """Authenticate an existing user and return an access token."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    db.add(
        AuditLog(
            user_id=user.id,
            action="user.login",
            resource_type="user",
            resource_id=str(user.id),
            request_id=request_id,
            detail=f"Authenticated user {user.email}",
        )
    )
    db.commit()

    token = create_access_token(subject=str(user.id))
    return Token(access_token=token, token_type="bearer")
