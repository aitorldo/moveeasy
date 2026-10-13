from moveeasy.domain.enums import InvalidImageReason, WeakPasswordReason


class DomainError(Exception):
    """Base de los errores de dominio."""


class InvalidImageError(DomainError):
    def __init__(self, reason: InvalidImageReason) -> None:
        self.reason = reason
        super().__init__(f"Imagen inválida: {reason.name}")


class InvalidCatalogError(DomainError, ValueError):
    """El catálogo incumple sus invariantes."""


class InvalidPackingRulesError(DomainError, ValueError):
    """Las reglas de embalaje incumplen sus invariantes."""


class InvalidInventoryError(DomainError, ValueError):
    """Un inventario (objeto, habitación o conjunto de habitaciones) incumple sus invariantes."""


class PlanTooLargeError(InvalidInventoryError):
    """El plan de cajas superaría el máximo de cajas (límite de recursos, spec 06 RN-12)."""


class InvalidEmailError(DomainError, ValueError):
    """El email no cumple el formato (el mensaje no incluye el valor recibido)."""


class WeakPasswordError(DomainError, ValueError):
    """La contraseña incumple la política. Solo lleva el motivo, nunca la contraseña."""

    def __init__(self, reason: WeakPasswordReason) -> None:
        self.reason = reason
        super().__init__(f"Contraseña no válida: {reason.name}")


class NoBoxesMatchError(DomainError):
    """No hay cajas que etiquetar: la mudanza no tiene cajas o los filtros no devuelven ninguna
    (spec 08 §5.1)."""


class TooManyBoxesError(DomainError):
    """Se piden más etiquetas que el máximo por PDF (spec 08 §5.5)."""


# --- Spec 09 (planificador de mudanza) ---


class InvalidTaskCatalogError(DomainError, ValueError):
    """El catálogo de tareas del planificador incumple sus reglas (nombra la tarea y el campo)."""


class PlannerNotFoundError(DomainError):
    """La mudanza no tiene planificador todavía."""


class VersionConflictError(DomainError):
    """`expected_version` no coincide con la versión guardada (otra pestaña se adelantó)."""


class InvalidMoveDateError(DomainError, ValueError):
    """La fecha de mudanza está fuera de [hoy, hoy + 730 días] (spec 09 §5.1)."""


class ItemNotFoundError(DomainError):
    """La tarea no existe o es de otro usuario (indistinguibles, spec 09 §6)."""


class LimitReachedError(DomainError):
    """Se alcanzó el máximo de tareas personalizadas o totales del planificador."""


class TemplateItemNotDeletableError(DomainError):
    """Las tareas de plantilla no se borran: se omiten (spec 09 §5.5)."""


class InvalidDueDateError(DomainError, ValueError):
    """La fecha límite está fuera de [hoy, fecha de mudanza + 60 días]."""


class InvalidPlannerTextError(DomainError, ValueError):
    """Título o nota vacíos, demasiado largos o con contenido no admitido."""


class ExpectedVersionRequiredError(DomainError, ValueError):
    """Actualizar un planificador existente exige `expected_version` (spec 09 caso 9)."""


# --- Spec 03c (control de registro) ---


class RegistrationClosedError(DomainError):
    """El registro público está cerrado."""


class CaptchaRequiredError(DomainError):
    """Falta el token de captcha."""


class CaptchaFailedError(DomainError):
    """El token de captcha no es válido (inválido, usado, caducado, otra acción u otro host)."""


class CaptchaUnavailableError(DomainError):
    """El servicio de captcha no está disponible o está mal configurado (fail-closed)."""


# --- Spec 11 (presupuesto orientativo) ---


class InvalidMunicipalityCatalogError(DomainError, ValueError):
    """El catálogo de municipios incumple sus reglas (nombra el municipio y el campo)."""


class UnknownMunicipalityError(DomainError, ValueError):
    """El código de municipio no existe en el catálogo (mal formado, inexistente o vacío)."""


class InvalidSearchQueryError(DomainError, ValueError):
    """El texto o el límite de la búsqueda de municipios no son válidos."""


class InvalidTariffError(DomainError, ValueError):
    """El tarifario incumple sus reglas (nombra el parámetro)."""


class InvalidBudgetInputsError(DomainError, ValueError):
    """Las entradas del presupuesto no son válidas (rangos o valores no permitidos)."""


class EstimateNotSupportedError(DomainError):
    """Mudanza que no se estima (islas, Ceuta, Melilla o fuera del catálogo)."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Estimación no soportada: {reason}")


class NoInventoryError(DomainError):
    """La mudanza no tiene inventario del que calcular volumen ni cajas."""


class BudgetUnavailableError(DomainError):
    """No hay tarifario o catálogo de municipios cargado: el presupuesto no está disponible."""


# --- Spec 13 (datos de la mudanza) ---


class InvalidMoveProfileError(DomainError, ValueError):
    """Un dato compartido de la mudanza no es válido (municipio, planta, ascensor o modo)."""


class InvalidScenarioError(DomainError, ValueError):
    """El escenario elegido no es uno de los tres del presupuesto."""
