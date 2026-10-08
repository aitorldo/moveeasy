from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from moveeasy.application.dto import QuotaStatus
from moveeasy.domain.user import User


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)  # el dominio exige 12-128; esto acota lo que se parsea
    # Obligatorio con captcha activo (spec 03c); lo valida el caso de uso, no el esquema, para que
    # un token ausente o mal formado dé CAPTCHA_REQUIRED / CAPTCHA_FAILED y no un 422 genérico.
    captcha_token: str | None = Field(default=None, max_length=4096)


class PublicConfigCaptcha(BaseModel):
    provider: str
    site_key: str


class PublicConfigRegistration(BaseModel):
    open: bool
    captcha: PublicConfigCaptcha | None


class PublicConfigResponse(BaseModel):
    registration: PublicConfigRegistration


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


class AnalysisQuotaResponse(BaseModel):
    limit: int
    used: int
    resets_at: datetime  # próxima medianoche UTC


class UserResponse(BaseModel):
    id: UUID
    email: str
    created_at: datetime
    analysis_quota: AnalysisQuotaResponse

    @classmethod
    def from_user(cls, user: User, quota: QuotaStatus) -> "UserResponse":
        return cls(
            id=user.id,
            email=user.email.value,
            created_at=user.created_at,
            analysis_quota=AnalysisQuotaResponse(
                limit=quota.limit, used=quota.used, resets_at=quota.resets_at
            ),
        )


class DeleteAccountRequest(BaseModel):
    password: str = Field(max_length=256)
