"""Tabla FIJA de frases de `applies_because` (spec 07c §5.4): hoja de perfil → frase en español.

Sin plantillas dinámicas: el texto no incorpora datos del usuario, solo cuál de sus respuestas del
cuestionario explica la tarea (D7). Si un dato está en `unknown`, la tarea aparece por
sobreinclusión (spec 09 §5.3) y la frase lo dice así.
"""

from moveeasy.domain.planner import Condition, Profile
from moveeasy.domain.planner_rules import ProfileReason, profile_reasons

BOOLEAN_PHRASES: dict[str, str] = {
    "change_municipality": "Indicaste que cambias de municipio",
    "has_pets": "Indicaste que tienes mascotas",
    "has_school_children": "Indicaste que hay niños en edad escolar",
    "needs_storage": "Indicaste que necesitas un trastero o guardamuebles",
}

ENUM_PHRASES: dict[tuple[str, str], str] = {
    ("moving_mode", "company"): "Indicaste que te mudas con una empresa",
    ("moving_mode", "self"): "Indicaste que te mudas por tu cuenta",
    ("moving_mode", "mixed"): "Indicaste que combinas una empresa con tu propia ayuda",
    ("housing_origin", "rented"): "Indicaste que la vivienda actual es de alquiler",
    ("housing_origin", "owned"): "Indicaste que la vivienda actual es de tu propiedad",
    ("housing_origin", "other"): "Indicaste otra situación para la vivienda actual",
    ("elevator_origin", "yes"): "Indicaste que hay ascensor en la vivienda actual",
    ("elevator_origin", "no"): "Indicaste que no hay ascensor en la vivienda actual",
    ("elevator_destination", "yes"): "Indicaste que hay ascensor en la vivienda nueva",
    ("elevator_destination", "no"): "Indicaste que no hay ascensor en la vivienda nueva",
}

_ASSUMED_TAIL = ", así que se incluye por si te aplica"
UNKNOWN_PHRASES: dict[str, str] = {
    "moving_mode": "Aún no has indicado cómo te mudas" + _ASSUMED_TAIL,
    "housing_origin": "Aún no has indicado si la vivienda actual es de alquiler" + _ASSUMED_TAIL,
    "elevator_origin": "Aún no has indicado si hay ascensor en la vivienda actual" + _ASSUMED_TAIL,
    "elevator_destination": "Aún no has indicado si hay ascensor en la vivienda nueva"
    + _ASSUMED_TAIL,
}


def phrase_for(reason: ProfileReason) -> str | None:
    """Frase de una hoja de perfil que se cumple; `None` si la tabla no la conoce."""
    field = reason.leaf.field
    if reason.assumed:
        return UNKNOWN_PHRASES.get(field)
    if isinstance(reason.actual, bool):
        return BOOLEAN_PHRASES.get(field)
    return ENUM_PHRASES.get((field, str(reason.actual)))


def applies_because(condition: Condition | None, profile: Profile) -> list[str]:
    """Frases (sin repetir, en el orden de la condición) de lo que explica la tarea. El plan de
    cajas NO se evalúa (D9): `depends_on_facts` lo señala aparte."""
    phrases: list[str] = []
    for reason in profile_reasons(condition, profile):
        phrase = phrase_for(reason)
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    return phrases
