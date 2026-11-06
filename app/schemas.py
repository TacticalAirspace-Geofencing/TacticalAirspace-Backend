from pydantic import BaseModel, EmailStr
from typing import Optional

#ROLE SCHEMAS:
class RoleCreate(BaseModel):
    role_name: str
    hierarcy_level: int
    description: Optional[str] = None

class RoleResponse(RoleCreate):
    id: int
    class Config:
        from_attributes = True#converter JSON

#USER SCHEMAS:
class UserCreate(BaseModel):
    user_name: str
    email: EmailStr
    password: str
    role_id: int

class UserLogin(BaseModel):
    user_name: str
    password: str

class UserResponse(BaseModel):
    user_id: int
    user_name: str
    email: str
    role_id: int
    is_active: bool
    class Config:
        from_attributes = True# JSON

class LoginResponse(BaseModel):
    message: str
    user: UserResponse

#TOKEN SCHEMAS:
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[int] = None
    user_name: Optional[str] = None

#NOTE: Pydantic db_user['user_id'] >>> wrong but, Pydantic db_user.user_id >>> true. So pydantic important
#NOTE-2: EmailStr check the email addresses "@,.com,.org...".