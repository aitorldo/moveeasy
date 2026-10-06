"""Modelos ORM (spec 03 §7). Viven en el esquema propio `moveeasy` (RN-15)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "moveeasy"


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "analysis_quota_override >= 0", name="users_analysis_quota_override_non_negative"
        ),
        CheckConstraint(
            "assistant_quota_override >= 0", name="users_assistant_quota_override_non_negative"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)  # ya normalizado por `Email`
    password_hash: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Spec 03b: cuota diaria propia (privilegio por user_id, nunca por email). NULL = la de defecto.
    analysis_quota_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Spec 07a RN-18: cuota propia del asistente, independiente de la de análisis
    assistant_quota_override: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RefreshTokenModel(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"), index=True
    )
    family_id: Mapped[UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UsageCounterModel(Base):
    __tablename__ = "usage_counters"
    __table_args__ = (CheckConstraint("count >= 0", name="usage_counters_count_non_negative"),)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"), primary_key=True
    )
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)  # fecha UTC
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    count: Mapped[int] = mapped_column(BigInteger)


class GlobalUsageCounterModel(Base):
    """Tope global diario (spec 03b): lo consumen solo los usuarios sin override."""

    __tablename__ = "global_usage_counters"
    __table_args__ = (
        CheckConstraint("count >= 0", name="global_usage_counters_count_non_negative"),
    )

    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)  # fecha UTC
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    count: Mapped[int] = mapped_column(BigInteger)


# --- Spec 06 §5: inventario. `owner_id` se repite en habitaciones y objetos y las claves foráneas
# son COMPUESTAS (id, owner_id): aunque un bug de la aplicación se equivocase, la BD no admite
# una habitación de un usuario colgando de la mudanza de otro (A01, defensa en profundidad). ------


class MoveModel(Base):
    __tablename__ = "moves"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="moves_id_owner_id_key"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="moves_name_length"),
        Index("ix_moves_owner_id", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    move_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RoomModel(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("id", "owner_id", name="rooms_id_owner_id_key"),
        ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="rooms_move_owner_fkey",
        ),
        CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="rooms_name_length"),
        CheckConstraint("position >= 0", name="rooms_position_non_negative"),
        Index("ix_rooms_owner_id", "owner_id"),
        Index("ix_rooms_move_id", "move_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    move_id: Mapped[UUID] = mapped_column()
    owner_id: Mapped[UUID] = mapped_column()
    name: Mapped[str] = mapped_column(String(80))
    room_type: Mapped[str] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RoomItemModel(Base):
    __tablename__ = "room_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["room_id", "owner_id"],
            [f"{SCHEMA}.rooms.id", f"{SCHEMA}.rooms.owner_id"],
            ondelete="CASCADE",
            name="room_items_room_owner_fkey",
        ),
        CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="room_items_name_length"),
        CheckConstraint("char_length(notes) <= 200", name="room_items_notes_length"),
        CheckConstraint("quantity BETWEEN 1 AND 1000", name="room_items_quantity_range"),
        CheckConstraint(
            "unit_volume_m3 IS NULL OR unit_volume_m3 > 0", name="room_items_volume_positive"
        ),
        CheckConstraint(
            "volume_source IN ('catalog', 'model_estimate', 'user')",
            name="room_items_volume_source_values",
        ),
        CheckConstraint("source IN ('ai', 'manual')", name="room_items_source_values"),
        CheckConstraint("status IN ('confirmed', 'needs_review')", name="room_items_status_values"),
        CheckConstraint(
            "status <> 'confirmed' OR unit_volume_m3 IS NOT NULL",
            name="room_items_confirmed_has_volume",
        ),
        Index("ix_room_items_owner_id", "owner_id"),
        Index("ix_room_items_room_id", "room_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    room_id: Mapped[UUID] = mapped_column()
    owner_id: Mapped[UUID] = mapped_column()
    catalog_key: Mapped[str | None] = mapped_column(String(50), nullable=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[int] = mapped_column(Integer)
    approximate: Mapped[bool] = mapped_column(Boolean)
    unit_volume_m3: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    volume_source: Mapped[str] = mapped_column(String(16))
    width_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 1), nullable=True)
    depth_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 1), nullable=True)
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 1), nullable=True)
    fragile: Mapped[bool] = mapped_column(Boolean)
    boxable: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str] = mapped_column(String(200))
    catalog_snapshot_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # RN-10 (columna añadida a la tabla de la spec §5): un objeto editado ya no lo sustituye
    # `replace_ai`
    user_edited: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
