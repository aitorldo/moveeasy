from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from moveeasy.domain.user import User


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)  # el dominio exige 12-128; esto acota lo que se parsea


class LoginRequest(BaseModel):
    # `str` y no `EmailStr`: un email mal formado es un 401 genérico, igual que uno desconocido
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)


class RegisterResponse(BaseModel):
    id: UUID
    email: str

    @classmethod
    def from_user(cls, user: User) -> "RegisterResponse":
        return cls(id=user.id, email=user.email.value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - tipo de esquema OAuth2, no un secreto
    expires_in: int


class UserResponse(BaseModel):
    id: UUID
    email: str
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> "UserResponse":
        return cls(id=user.id, email=user.email.value, created_at=user.created_at)
