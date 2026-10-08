"""Spec 09 §5 y casos límite 1-8, 10, 13, 16-18, 20: reglas puras del planificador."""

from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from moveeasy.domain.exceptions import (
    InvalidDueDateError,
    InvalidMoveDateError,
    InvalidPlannerTextError,
)
from moveeasy.domain.planner import (
    AllOf,
    AnyOf,
    HousingOrigin,
    ItemStatus,
    Leaf,
    MovingMode,
    Phase,
    PlanFacts,
    Priority,
    Profile,
    Tri,
    Urgency,
)
from moveeasy.domain.planner_rules import (
    ConditionEvaluator,
    DueDateCalculator,
    compute_progress,
    compute_urgency,
    phase_for,
    reconcile,
    sanitize_planner_text,
    sort_items,
    validate_due_date,
    validate_move_date,
)
from tests.unit.domain.planner_helpers import (
    NOW,
    apply_result,
    big,
    catalog,
    fragile,
    item,
    pets,
    tpl,
)

TODAY = date(2026, 10, 8)  # jueves
MOVE = date(2026, 12, 15)  # martes
NO_FACTS = PlanFacts()
EVAL = ConditionEvaluator()


# --- Fecha de mudanza (caso 1) ---------------------------------------------------------------


@pytest.mark.parametrize("delta", [0, 1, 365, 730])
def test_case1_valid_move_dates(delta):
    validate_move_date(TODAY + timedelta(days=delta), TODAY)


@pytest.mark.parametrize("delta", [-1, 731, 5000, -365])
def test_case1_invalid_move_dates(delta):
    with pytest.raises(InvalidMoveDateError):
        validate_move_date(TODAY + timedelta(days=delta), TODAY)


# --- Fases ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "phase"),
    [
        (-100, Phase.TWO_MONTHS),
        (-60, Phase.TWO_MONTHS),
        (-31, Phase.TWO_MONTHS),
        (-30, Phase.ONE_MONTH),
        (-8, Phase.ONE_MONTH),
        (-7, Phase.ONE_WEEK),
        (-1, Phase.ONE_WEEK),
        (0, Phase.D_DAY),
        (1, Phase.AFTER),
        (60, Phase.AFTER),
    ],
)
def test_phase_for_boundaries(days, phase):
    assert phase_for(days) is phase


# --- Calculadora de fechas (§5.2, casos 2 y 3) ---------------------------------------------


def calc(offset, bd=False, move=MOVE, today=TODAY):
    return DueDateCalculator().calculate(move, offset, bd, today)


def test_due_date_is_move_date_plus_offset():
    result = calc(-20)
    assert (result.due_date, result.compressed) == (MOVE - timedelta(days=20), False)


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (-24, date(2026, 11, 20)),  # sábado 21/11 → viernes anterior (antes del día D)
        (-23, date(2026, 11, 20)),  # domingo 22/11 → viernes anterior
        (-22, date(2026, 11, 23)),
    ],  # lunes: sin cambios
)
def test_case3_business_day_before_the_move_goes_to_the_previous_friday(offset, expected):
    assert calc(offset, bd=True).due_date == expected


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (4, date(2026, 12, 21)),  # sábado 19/12 → lunes siguiente (después del día D)
        (5, date(2026, 12, 21)),  # domingo 20/12 → lunes siguiente
        (6, date(2026, 12, 21)),
    ],  # lunes: sin cambios
)
def test_case3_business_day_after_the_move_goes_to_the_next_monday(offset, expected):
    assert calc(offset, bd=True).due_date == expected


def test_case3_the_move_day_itself_on_a_weekend_goes_back_to_friday():
    saturday_move = date(2026, 12, 19)
    assert calc(0, bd=True, move=saturday_move).due_date == date(2026, 12, 18)


def test_case3_without_business_day_weekends_are_kept():
    assert calc(-24, bd=False).due_date == date(2026, 11, 21)


def test_case2_short_notice_compresses_due_dates_to_today_without_changing_phase():
    move = TODAY + timedelta(days=10)
    result = calc(-45, move=move)  # tarea de 2_months con 10 días de margen
    assert (result.due_date, result.compressed) == (TODAY, True)
    assert phase_for(-45) is Phase.TWO_MONTHS  # la fase la fija la plantilla, no la fecha


def test_compression_applies_to_the_adjusted_business_date():
    # sábado 7/11 con BD → viernes 6/11, que sigue siendo futuro: no se comprime
    assert calc(-38, bd=True, today=date(2026, 11, 5)).compressed is False
    assert calc(-38, bd=True, today=date(2026, 11, 7)).compressed is True


def test_a_task_due_exactly_today_is_not_compressed():
    assert calc(-68 + 60, move=TODAY + timedelta(days=8)).compressed is False


def test_case20_today_comes_from_the_caller_around_midnight():
    before = calc(-67, move=date(2026, 12, 15), today=date(2026, 10, 9))
    after = calc(-67, move=date(2026, 12, 15), today=date(2026, 10, 10))
    assert before.compressed is False and after.compressed is True


# --- Fecha límite reprogramada (§5.5, caso 11) ---------------------------------------------


@pytest.mark.parametrize("due", [TODAY, MOVE, MOVE + timedelta(days=60)])
def test_due_dates_inside_the_range_are_valid(due):
    validate_due_date(due, MOVE, TODAY)


@pytest.mark.parametrize("due", [TODAY - timedelta(days=1), MOVE + timedelta(days=61)])
def test_case11_due_dates_outside_the_range_are_invalid(due):
    with pytest.raises(InvalidDueDateError):
        validate_due_date(due, MOVE, TODAY)


# --- Evaluador de condiciones (§5.3, casos 4 y 5) ------------------------------------------


def test_no_condition_means_everyone():
    assert EVAL.evaluate(None, Profile(), NO_FACTS)


def test_case4_unknown_enums_satisfy_eq_and_in_so_tasks_are_over_included():
    company = Leaf("moving_mode", "in", ("company", "mixed"))
    assert EVAL.evaluate(company, Profile(), NO_FACTS)  # unknown por defecto
    assert EVAL.evaluate(Leaf("housing_origin", "eq", "rented"), Profile(), NO_FACTS)


def test_known_enums_are_matched_strictly():
    company = Leaf("moving_mode", "in", ("company", "mixed"))
    assert EVAL.evaluate(company, Profile(moving_mode=MovingMode.COMPANY), NO_FACTS)
    assert not EVAL.evaluate(company, Profile(moving_mode=MovingMode.SELF), NO_FACTS)
    rented = Leaf("housing_origin", "eq", "rented")
    assert not EVAL.evaluate(rented, Profile(housing_origin=HousingOrigin.OWNED), NO_FACTS)


def test_case4_booleans_default_to_false_and_are_not_included():
    assert not EVAL.evaluate(pets(), Profile(), NO_FACTS)
    assert EVAL.evaluate(pets(), Profile(has_pets=True), NO_FACTS)


def test_case5_null_facts_make_leaves_false():
    assert not EVAL.evaluate(fragile(), Profile(), NO_FACTS)
    assert not EVAL.evaluate(big(), Profile(), PlanFacts(total_boxes=None))
    assert EVAL.evaluate(fragile(), Profile(), PlanFacts(has_fragile_items=True))


@pytest.mark.parametrize(("boxes", "expected"), [(59, False), (60, True), (61, True), (0, False)])
def test_gte_on_total_boxes(boxes, expected):
    assert EVAL.evaluate(big(), Profile(), PlanFacts(total_boxes=boxes)) is expected


def test_all_and_any_combine_children():
    both = AllOf((pets(), Leaf("has_school_children", "is_true")))
    either = AnyOf(
        (Leaf("elevator_origin", "in", ("yes",)), Leaf("elevator_destination", "in", ("yes",)))
    )
    assert not EVAL.evaluate(both, Profile(has_pets=True), NO_FACTS)
    assert EVAL.evaluate(both, Profile(has_pets=True, has_school_children=True), NO_FACTS)
    assert EVAL.evaluate(either, Profile(), NO_FACTS)  # ambos unknown → sobre-inclusión
    assert not EVAL.evaluate(
        either, Profile(elevator_origin=Tri.NO, elevator_destination=Tri.NO), NO_FACTS
    )


# --- Saneado de texto (§5.7, caso 13) ---------------------------------------------------------


def test_case13_markup_quotes_and_emojis_are_kept_as_plain_text():
    assert (
        sanitize_planner_text('<script>alert("x")</script> 🍷', 120)
        == '<script>alert("x")</script> 🍷'
    )


def test_case13_control_chars_and_newlines_are_neutralised():
    assert sanitize_planner_text("a\x00b\nc\td\x1b[31m‮", 50) == "ab c d[31m"


def test_case13_text_is_nfc_trimmed_and_spaces_collapsed():
    import unicodedata

    assert (
        sanitize_planner_text(unicodedata.normalize("NFD", "  camión   rápido "), 30)
        == "camión rápido"
    )


@pytest.mark.parametrize("bad", ["", "   ", "\n\t", "\x00\x01", None, 5, b"x", ["a"]])
def test_case13_empty_or_non_text_is_rejected(bad):
    with pytest.raises(InvalidPlannerTextError):
        sanitize_planner_text(bad, 120)


def test_case13_too_long_text_is_rejected_not_truncated():
    with pytest.raises(InvalidPlannerTextError):
        sanitize_planner_text("x" * 121, 120)
    assert len(sanitize_planner_text("x" * 120, 120)) == 120
    with pytest.raises(InvalidPlannerTextError):
        sanitize_planner_text("x" * 10_000, 280)


def test_empty_notes_are_allowed_when_requested():
    assert sanitize_planner_text("  ", 280, allow_empty=True) == ""


# --- Urgencia (§5.6) ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("delta", "urgency"),
    [(-1, Urgency.OVERDUE), (0, Urgency.DUE_SOON), (7, Urgency.DUE_SOON), (8, Urgency.UPCOMING)],
)
def test_urgency_of_pending_items(delta, urgency):
    assert compute_urgency(item(due=TODAY + timedelta(days=delta)), TODAY) is urgency


@pytest.mark.parametrize("status", [ItemStatus.DONE, ItemStatus.SKIPPED])
def test_done_and_skipped_have_no_urgency(status):
    assert compute_urgency(item(status=status, due=TODAY - timedelta(days=9)), TODAY) is None


# --- Orden (§5.2, caso 17) ---------------------------------------------------------------------


def test_case17_order_is_date_then_priority_then_catalog_order_then_creation_then_id():
    a = item("a", due=date(2026, 11, 1), priority=Priority.NORMAL, order=20)
    b = item("b", due=date(2026, 11, 1), priority=Priority.HIGH, order=30)
    c = item("c", due=date(2026, 10, 30), priority=Priority.LOW, order=10)
    d = item("d", due=date(2026, 11, 1), priority=Priority.NORMAL, order=10)
    assert [i.template_id for i in sort_items([a, b, c, d])] == ["c", "b", "d", "a"]


def test_case17_ties_are_broken_deterministically_whatever_the_input_order():
    items = [item(f"t{i}", due=date(2026, 11, 1)) for i in range(8)]
    forward = [i.id for i in sort_items(items)]
    backward = [i.id for i in sort_items(list(reversed(items)))]
    assert forward == backward


# --- Progreso (§5.8, casos 16 y 18) ------------------------------------------------------------


def test_progress_counts_percent_phases_overdue_and_next():
    items = [
        item("a", ItemStatus.DONE, phase=Phase.TWO_MONTHS, due=date(2026, 10, 1)),
        item("b", ItemStatus.SKIPPED, phase=Phase.TWO_MONTHS, due=date(2026, 10, 2)),
        item("c", phase=Phase.ONE_MONTH, due=date(2026, 10, 1)),  # vencida
        item("d", phase=Phase.ONE_MONTH, due=date(2026, 10, 20)),
        *[item(f"e{i}", phase=Phase.ONE_WEEK, due=date(2026, 11, 1 + i)) for i in range(5)],
    ]
    p = compute_progress(items, TODAY)
    assert (p.total, p.done, p.skipped) == (9, 1, 1)
    assert p.percent_done == round(100 * 1 / 8, 1)
    assert p.overdue == 1
    two = next(x for x in p.by_phase if x.phase is Phase.TWO_MONTHS)
    assert (two.total, two.done, two.skipped) == (2, 1, 1)
    assert [i.template_id for i in p.next_pending] == ["c", "d", "e0", "e1", "e2"]  # 5, por fecha


def test_case16_percent_is_zero_when_everything_is_skipped():
    p = compute_progress([item(status=ItemStatus.SKIPPED), item("b", ItemStatus.SKIPPED)], TODAY)
    assert p.percent_done == 0.0 and compute_progress([], TODAY).percent_done == 0.0


def test_percent_is_100_when_all_non_skipped_are_done():
    items = [item("a", ItemStatus.DONE), item("b", ItemStatus.DONE), item("c", ItemStatus.SKIPPED)]
    assert compute_progress(items, TODAY).percent_done == 100.0


def test_case18_a_past_move_date_still_counts_after_phase_items():
    items = [item("a", phase=Phase.AFTER, due=date(2026, 9, 1))]
    p = compute_progress(items, TODAY)
    assert p.overdue == 1 and p.total == 1


# --- Reconciliación: matriz de estados (§5.4, casos 5-8) ------------------------------------

BASE = catalog(
    tpl("always", offset=-20),
    tpl("pets", offset=-15, cond=pets()),
    tpl("fragile", offset=-10, cond=fragile()),
    tpl("overridable", offset=-12),
)


def run(items, cat=BASE, profile=None, facts=NO_FACTS, move=MOVE, today=TODAY):
    return reconcile(items, cat, profile or Profile(), facts, move, today)


def test_ca1_ca2_first_run_creates_the_applicable_tasks_in_catalog_order():
    result = run([])
    assert [d.template_id for d in result.creates] == ["always", "overridable"]
    assert (result.updates, result.removes, result.kept) == ((), (), 0)


def test_ca2_same_input_gives_same_output_and_order():
    assert run([]) == run([])


def test_case5_facts_make_dependent_tasks_appear_on_regenerate():
    first = apply_result([], run([]))
    assert "fragile" not in {i.template_id for i in first}
    second = run(first, facts=PlanFacts(has_fragile_items=True))
    assert [d.template_id for d in second.creates] == ["fragile"]


def test_case6_pending_tasks_are_updated_when_the_date_changes():
    items = apply_result([], run([]))
    result = run(items, move=MOVE + timedelta(days=7))
    assert {u.draft.template_id for u in result.updates} == {"always", "overridable"}
    assert all(
        u.draft.due_date > d.due_date for u in result.updates for d in items if d.id == u.item_id
    )


def test_case6_done_and_skipped_are_never_touched_by_a_date_change():
    items = apply_result([], run([]))
    done = item("always", ItemStatus.DONE, due=date(2026, 1, 1))
    skipped = item("overridable", ItemStatus.SKIPPED, due=date(2026, 1, 2))
    result = run([done, skipped], move=MOVE + timedelta(days=30))
    assert result.updates == () and result.removes == () and result.creates == ()
    assert result.kept == 2 and items  # nada que cambiar


def test_case6_rescheduled_pending_tasks_keep_their_date_but_get_other_updates():
    mine = item(
        "always", due=date(2026, 12, 30), overridden=True, title="Título viejo", compressed=True
    )
    (update,) = run([mine]).updates
    assert update.draft.title == "T always"  # el contenido sí se actualiza
    assert (update.draft.due_date, update.draft.compressed) == (date(2026, 12, 30), True)


def test_case6_custom_tasks_are_never_touched_or_removed():
    custom = item(custom=True, due=date(2026, 1, 1))
    result = run([custom], profile=Profile(has_pets=True))
    assert custom.id not in {u.item_id for u in result.updates} | set(result.removes)


def test_case7_pending_tasks_disappear_but_done_ones_stay_when_the_condition_stops_holding():
    pending_pets = item("pets", due=date(2026, 11, 30))
    done_pets = item("pets", ItemStatus.DONE, due=date(2026, 11, 30))
    assert run([pending_pets]).removes == (pending_pets.id,)
    assert run([done_pets]).removes == ()
    skipped = item("pets", ItemStatus.SKIPPED)
    assert run([skipped]).removes == ()


def test_removing_a_template_from_the_catalog_removes_only_pending_items():
    gone_pending, gone_done = item("gone"), item("gone2", ItemStatus.DONE)
    assert run([gone_pending, gone_done]).removes == (gone_pending.id,)


def test_catalog_text_changes_update_pending_but_not_done_items():
    pending = item("always", title="viejo", due=MOVE - timedelta(days=20))
    done = item("overridable", ItemStatus.DONE, title="viejo")
    result = run([pending, done])
    assert [u.item_id for u in result.updates] == [pending.id]


def test_kept_counts_template_items_left_as_they_are():
    items = apply_result([], run([]))
    assert run(items).kept == 2


def test_case2_ca3_short_notice_creates_compressed_drafts_in_their_original_phase():
    move = TODAY + timedelta(days=10)
    cat = catalog(tpl("early", phase=Phase.TWO_MONTHS, offset=-50))
    (draft,) = run([], cat, move=move).creates
    assert (draft.due_date, draft.compressed, draft.phase) == (TODAY, True, Phase.TWO_MONTHS)


# --- Idempotencia (caso 8, CA-4) ---------------------------------------------------------------


def test_case8_ca4_reconciling_twice_in_a_row_changes_nothing():
    profile = Profile(has_pets=True, moving_mode=MovingMode.COMPANY)
    facts = PlanFacts(has_fragile_items=True, total_boxes=70)
    first = run([], profile=profile, facts=facts)
    items = apply_result([], first)
    again = run(items, profile=profile, facts=facts)
    assert (again.creates, again.updates, again.removes) == ((), (), ())
    assert again.kept == len(items)


profiles = st.builds(
    Profile,
    moving_mode=st.sampled_from(MovingMode),
    housing_origin=st.sampled_from(HousingOrigin),
    elevator_origin=st.sampled_from(Tri),
    elevator_destination=st.sampled_from(Tri),
    change_municipality=st.booleans(),
    has_pets=st.booleans(),
    has_school_children=st.booleans(),
    needs_storage=st.booleans(),
)
facts_st = st.builds(
    PlanFacts,
    has_fragile_items=st.booleans(),
    total_boxes=st.one_of(st.none(), st.integers(0, 200)),
)


@settings(max_examples=60, deadline=None)
@given(
    p1=profiles,
    f1=facts_st,
    p2=profiles,
    f2=facts_st,
    shift=st.integers(0, 400),
    today_shift=st.integers(0, 60),
    statuses=st.lists(st.sampled_from(ItemStatus), min_size=0, max_size=6),
)
def test_property_reconcile_is_idempotent_and_never_touches_what_the_user_closed(
    p1, f1, p2, f2, shift, today_shift, statuses
):
    today = TODAY + timedelta(days=today_shift)
    move = today + timedelta(days=shift)
    cat = catalog(
        tpl("a", Phase.TWO_MONTHS, -50, pets(), True),
        tpl("b", Phase.ONE_MONTH, -20, fragile(), False, order=20),
        tpl("c", Phase.ONE_WEEK, -3, big(), True, order=30),
        tpl("d", Phase.AFTER, 7, None, True, order=40),
    )
    items = apply_result([], reconcile([], cat, p1, f1, move, today))
    # el usuario cierra algunas tareas
    closed = {}
    for current, status in zip(items, statuses, strict=False):
        if status is not ItemStatus.PENDING:
            from dataclasses import replace

            closed[current.id] = replace(current, status=status)
    items = [closed.get(i.id, i) for i in items]
    first = reconcile(items, cat, p2, f2, move, today)
    after = apply_result(items, first)
    assert reconcile(after, cat, p2, f2, move, today) == reconcile(after, cat, p2, f2, move, today)
    second = reconcile(after, cat, p2, f2, move, today)
    assert (second.creates, second.updates, second.removes) == ((), (), ())
    for original in closed.values():  # lo cerrado por el usuario sigue exactamente igual
        assert next(i for i in after if i.id == original.id) == original
    assert NOW  # (reloj fijo de los helpers)


# --- Motivos de una tarea (spec 07c §5.4, D9) ---------------------------------------------------

from moveeasy.domain.planner_rules import depends_on_facts, profile_reasons  # noqa: E402


def reason_pairs(condition, profile):
    return [(r.leaf.field, r.actual, r.assumed) for r in profile_reasons(condition, profile)]


def test_07c_a_task_without_condition_has_no_reasons_and_no_fact_dependency():
    assert profile_reasons(None, Profile()) == ()
    assert depends_on_facts(None) is False


def test_07c_a_satisfied_boolean_leaf_is_a_reason_and_an_unsatisfied_one_is_not():
    assert reason_pairs(pets(), Profile(has_pets=True)) == [("has_pets", True, False)]
    assert profile_reasons(pets(), Profile()) == ()


def test_07c_an_enum_satisfied_only_by_unknown_is_marked_as_assumed():
    company = Leaf("moving_mode", "in", ("company", "mixed"))
    assert reason_pairs(company, Profile(moving_mode=MovingMode.COMPANY)) == [
        ("moving_mode", "company", False)
    ]
    assert reason_pairs(company, Profile()) == [("moving_mode", "unknown", True)]
    assert profile_reasons(company, Profile(moving_mode=MovingMode.SELF)) == ()


def test_07c_fact_leaves_are_never_evaluated_nor_listed_but_are_reported():
    both = AllOf((Leaf("moving_mode", "in", ("self",)), big()))
    assert reason_pairs(both, Profile(moving_mode=MovingMode.SELF)) == [
        ("moving_mode", "self", False)
    ]
    assert depends_on_facts(both) is True and depends_on_facts(pets()) is False
    assert profile_reasons(fragile(), Profile()) == ()  # solo hechos: ningún motivo de perfil


def test_07c_an_all_requires_every_profile_leaf_and_an_any_lists_only_the_satisfied_ones():
    both = AllOf((pets(), Leaf("has_school_children", "is_true")))
    assert profile_reasons(both, Profile(has_pets=True)) == ()
    assert len(profile_reasons(both, Profile(has_pets=True, has_school_children=True))) == 2
    either = AnyOf(
        (Leaf("elevator_origin", "in", ("yes",)), Leaf("elevator_destination", "in", ("yes",)))
    )
    only_origin = Profile(elevator_origin=Tri.YES, elevator_destination=Tri.NO)
    assert reason_pairs(either, only_origin) == [("elevator_origin", "yes", False)]
    assert (
        profile_reasons(either, Profile(elevator_origin=Tri.NO, elevator_destination=Tri.NO)) == ()
    )


def test_07c_an_any_with_a_fact_branch_holds_without_profile_reasons():
    cond = AnyOf((pets(), fragile()))
    assert profile_reasons(cond, Profile()) == ()  # la rama de hechos la sostiene
    assert depends_on_facts(cond) is True


def test_07c_the_evaluator_is_unchanged_for_the_same_conditions():
    both = AllOf((Leaf("moving_mode", "in", ("self",)), big()))
    assert EVAL.evaluate(both, Profile(moving_mode=MovingMode.SELF), PlanFacts(total_boxes=61))
    assert not EVAL.evaluate(both, Profile(moving_mode=MovingMode.SELF), NO_FACTS)
