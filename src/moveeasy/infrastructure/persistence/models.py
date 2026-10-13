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
        # Spec 13: datos compartidos opcionales (NULL = sin indicar)
        CheckConstraint(
            "(origin_municipality IS NULL OR origin_municipality ~ '^[0-9]{5}$') "
            "AND (destination_municipality IS NULL OR destination_municipality ~ '^[0-9]{5}$')",
            name="moves_ine_codes",
        ),
        CheckConstraint(
            "(origin_floor IS NULL OR origin_floor BETWEEN 0 AND 30) "
            "AND (destination_floor IS NULL OR destination_floor BETWEEN 0 AND 30)",
            name="moves_floors",
        ),
        CheckConstraint(
            "(origin_elevator IS NULL OR origin_elevator IN ('yes', 'no', 'unknown')) "
            "AND (destination_elevator IS NULL "
            "OR destination_elevator IN ('yes', 'no', 'unknown'))",
            name="moves_elevator_values",
        ),
        CheckConstraint(
            "chosen_scenario IS NULL "
            "OR chosen_scenario IN ('company_full', 'company_transport', 'diy')",
            name="moves_chosen_scenario",
        ),
        CheckConstraint(
            "moving_mode IS NULL OR moving_mode IN ('company', 'self')", name="moves_moving_mode"
        ),
        Index("ix_moves_owner_id", "owner_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey(f"{SCHEMA}.users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    move_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    origin_municipality: Mapped[str | None] = mapped_column(String(5), nullable=True)
    origin_floor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    origin_elevator: Mapped[str | None] = mapped_column(String(8), nullable=True)
    destination_municipality: Mapped[str | None] = mapped_column(String(5), nullable=True)
    destination_floor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    destination_elevator: Mapped[str | None] = mapped_column(String(8), nullable=True)
    chosen_scenario: Mapped[str | None] = mapped_column(String(20), nullable=True)
    moving_mode: Mapped[str | None] = mapped_column(String(8), nullable=True)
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


class PlannerModel(Base):
    """Spec 09: planificador de mudanza, 1:1 con una mudanza (clave primaria = move_id)."""

    __tablename__ = "planners"
    __table_args__ = (
        UniqueConstraint("move_id", "owner_id", name="planners_move_owner_key"),
        ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="planners_move_owner_fkey",
        ),
        CheckConstraint("version >= 1", name="planners_version_positive"),
        CheckConstraint("catalog_version >= 1", name="planners_catalog_version_positive"),
        CheckConstraint(
            "moving_mode IN ('company', 'self', 'mixed', 'unknown')", name="planners_moving_mode"
        ),
        CheckConstraint(
            "housing_origin IN ('rented', 'owned', 'other', 'unknown')",
            name="planners_housing_origin",
        ),
        CheckConstraint(
            "elevator_origin IN ('yes', 'no', 'unknown') "
            "AND elevator_destination IN ('yes', 'no', 'unknown')",
            name="planners_elevator_values",
        ),
        Index("ix_planners_owner_id", "owner_id"),
    )

    move_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column()
    move_date: Mapped[date] = mapped_column(Date)
    moving_mode: Mapped[str] = mapped_column(String(8))
    housing_origin: Mapped[str] = mapped_column(String(8))
    elevator_origin: Mapped[str] = mapped_column(String(8))
    elevator_destination: Mapped[str] = mapped_column(String(8))
    change_municipality: Mapped[bool] = mapped_column(Boolean)
    has_pets: Mapped[bool] = mapped_column(Boolean)
    has_school_children: Mapped[bool] = mapped_column(Boolean)
    needs_storage: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(Integer)
    catalog_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChecklistItemModel(Base):
    __tablename__ = "checklist_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.planners.move_id", f"{SCHEMA}.planners.owner_id"],
            ondelete="CASCADE",
            name="checklist_items_planner_fkey",
        ),
        # Una tarea de plantilla por planificador (los NULL de las personalizadas no chocan)
        UniqueConstraint("move_id", "template_id", name="checklist_items_move_template_key"),
        CheckConstraint(
            "char_length(title) BETWEEN 1 AND 120", name="checklist_items_title_length"
        ),
        CheckConstraint("char_length(note) <= 280", name="checklist_items_note_length"),
        CheckConstraint(
            "phase IN ('2_months', '1_month', '1_week', 'd_day', 'after')",
            name="checklist_items_phase_values",
        ),
        CheckConstraint(
            "status IN ('pending', 'done', 'skipped')", name="checklist_items_status_values"
        ),
        CheckConstraint(
            "priority IN ('high', 'normal', 'low')", name="checklist_items_priority_values"
        ),
        CheckConstraint(
            "is_custom = (template_id IS NULL)", name="checklist_items_custom_has_no_template"
        ),
        CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="checklist_items_completed_at"
        ),
        Index("ix_checklist_items_owner_id", "owner_id"),
        Index("ix_checklist_items_move_due", "move_id", "due_date"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    move_id: Mapped[UUID] = mapped_column()
    owner_id: Mapped[UUID] = mapped_column()
    template_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(400))
    phase: Mapped[str] = mapped_column(String(8))
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8))
    priority: Mapped[str] = mapped_column(String(8))
    category: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_custom: Mapped[bool] = mapped_column(Boolean)
    compressed: Mapped[bool] = mapped_column(Boolean)
    due_date_overridden: Mapped[bool] = mapped_column(Boolean)
    note: Mapped[str] = mapped_column(String(280))
    guide_topic: Mapped[str | None] = mapped_column(String(60), nullable=True)
    assistant_prompt: Mapped[str | None] = mapped_column(String(200), nullable=True)
    app_link: Mapped[str | None] = mapped_column(String(16), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BudgetInputsModel(Base):
    """Spec 11: entradas del presupuesto, 1:1 con una mudanza (clave primaria = move_id)."""

    __tablename__ = "budget_inputs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["move_id", "owner_id"],
            [f"{SCHEMA}.moves.id", f"{SCHEMA}.moves.owner_id"],
            ondelete="CASCADE",
            name="budget_inputs_move_owner_fkey",
        ),
        CheckConstraint(
            "origin_municipality ~ '^[0-9]{5}$' AND destination_municipality ~ '^[0-9]{5}$'",
            name="budget_inputs_ine_codes",
        ),
        CheckConstraint(
            "origin_floor BETWEEN 0 AND 30 AND destination_floor BETWEEN 0 AND 30",
            name="budget_inputs_floors",
        ),
        CheckConstraint(
            "origin_elevator IN ('yes', 'no', 'unknown') "
            "AND destination_elevator IN ('yes', 'no', 'unknown')",
            name="budget_inputs_elevator_values",
        ),
        CheckConstraint(
            "distance_km_override IS NULL OR distance_km_override BETWEEN 1 AND 3000",
            name="budget_inputs_distance",
        ),
        CheckConstraint("diy_helpers BETWEEN 0 AND 6", name="budget_inputs_helpers"),
        Index("ix_budget_inputs_owner_id", "owner_id"),
    )

    move_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column()
    origin_municipality: Mapped[str] = mapped_column(String(5))
    destination_municipality: Mapped[str] = mapped_column(String(5))
    origin_floor: Mapped[int] = mapped_column(Integer)
    destination_floor: Mapped[int] = mapped_column(Integer)
    origin_elevator: Mapped[str] = mapped_column(String(8))
    destination_elevator: Mapped[str] = mapped_column(String(8))
    distance_km_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    needs_disassembly_assembly: Mapped[bool] = mapped_column(Boolean)
    diy_helpers: Mapped[int] = mapped_column(Integer)
    diy_helpers_paid: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
