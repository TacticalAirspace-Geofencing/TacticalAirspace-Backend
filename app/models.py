from sqlalchemy import Column, String, BigInteger, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from app.database import base


class Role(base):
    __tablename__ = "roles"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    role_name = Column(String, nullable=False)
    hierarcy_level = Column(BigInteger, nullable=False)
    description = Column(String, nullable=True)

    users = relationship("User", back_populates="role")

class User(base):
    __tablename__ = "users"
    user_id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)
    user_name = Column(String, unique=True, nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hashed = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)

    role_id = Column(BigInteger, ForeignKey("roles.id"), nullable=False)#ForeignKey
    role = relationship("Role", back_populates="users")


