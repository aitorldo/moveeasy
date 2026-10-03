"""Eventos de seguridad (RN-12): quién, desde dónde y qué; nunca contraseñas, tokens ni cabeceras.

Todos los valores que entran son de formato fijo (UUID, hash hexadecimal, IP validada o
`unknown`): no hay texto del usuario en una línea de log (sin inyección de saltos de línea).
"""

import hashlib
import hmac
import logging
from uuid import UUID

logger = logging.getLogger("moveeasy.security")


class SecurityLog:
    def __init__(self, secret: str) -> None:
        # Clave derivada: rotar JWT_SECRET rompe la correlación con logs antiguos (aceptado)
        self._key = hashlib.sha256(b"moveeasy/security-log/v1" + secret.encode()).digest()

    def __repr__(self) -> str:
        return "SecurityLog()"

    def email_hash(self, email: str) -> str:
        """HMAC del email normalizado: correlaciona intentos sin guardar el email."""
        digest = hmac.new(self._key, email.strip().lower().encode(), hashlib.sha256)
        return digest.hexdigest()[:16]

    def _emit(self, event: str, ip: str, **fields: str) -> None:
        extra = "".join(f" {name}={value}" for name, value in fields.items())
        logger.info("security_event event=%s ip=%s%s", event, ip, extra)

    def registered(self, user_id: UUID, ip: str) -> None:
        self._emit("register", ip, user_id=str(user_id))

    def login_success(self, user_id: UUID, ip: str) -> None:
        self._emit("login_success", ip, user_id=str(user_id))

    def login_failed(self, email: str, ip: str) -> None:
        self._emit("login_failed", ip, email_hash=self.email_hash(email))

    def login_throttled(self, email: str, ip: str) -> None:
        self._emit("login_throttled", ip, email_hash=self.email_hash(email))

    def refresh_reuse_detected(self, user_id: UUID | None, ip: str) -> None:
        fields = {"user_id": str(user_id)} if user_id else {}
        self._emit("refresh_reuse_detected", ip, **fields)

    def logout(self, user_id: UUID | None, ip: str) -> None:
        fields = {"user_id": str(user_id)} if user_id else {}
        self._emit("logout", ip, **fields)

    def account_deleted(self, user_id: UUID, ip: str) -> None:
        self._emit("account_deleted", ip, user_id=str(user_id))
