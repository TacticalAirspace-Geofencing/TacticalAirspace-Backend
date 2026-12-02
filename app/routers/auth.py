from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Role
from app import schemas, security
from app.dependencies import get_current_user

router = APIRouter(prefix="/auth", tags=["authentication"])

@router.post("/register", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(
        or_(
            User.user_name == user_data.user_name,
            User.email == str(user_data.email)
        )
    ).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="This user name or email already exists")

    # Veritabanında belirtilen role_id var mı kontrol et, yoksa varsayılan rol oluştur
    role = db.query(Role).filter(Role.id == user_data.role_id).first()
    if not role:
        role = db.query(Role).first()
        if not role:
            role = Role(role_name="Operator", hierarcy_level=1, description="Default system user")
            db.add(role)
            db.commit()
            db.refresh(role)

    new_user = User(
        user_name=user_data.user_name,
        email=str(user_data.email),
        password_hashed=security.hash_password(user_data.password),
        role_id=role.id,
        is_active=True
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@router.post("/login", response_model=schemas.Token, status_code=status.HTTP_200_OK)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Hem email hem de user_name ile giriş yapılabilmesini sağla
    existing_user = db.query(User).filter(
        or_(
            User.user_name == form_data.username,
            User.email == form_data.username
        )
    ).first()

    if not existing_user or not security.verify_password(form_data.password, existing_user.password_hashed):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email/username or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = security.create_access_token(
        data={"sub": str(existing_user.user_id), "user_name": existing_user.user_name}
    )
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=schemas.UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
