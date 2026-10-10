"""Spec 11 §11 y AC-15: `app_link: budget` en el planificador de la spec 09 (cambio ADITIVO)."""

from dataclasses import replace
from datetime import date

from moveeasy.domain.planner import AppLink, ItemStatus, PlanFacts, Profile
from moveeasy.domain.planner_rules import reconcile
from moveeasy.infrastructure.planner_catalog import JsonTaskCatalog
from tests.unit.domain.planner_helpers import apply_result, catalog, item, tpl

TODAY = date(2026, 10, 8)
MOVE = date(2026, 12, 15)


def test_the_closed_list_gains_budget_and_keeps_the_previous_links():
    assert {link.value for link in AppLink} == {"box_labels", "box_estimate", "budget"}


def run(items, cat):
    return reconcile(items, cat, Profile(), PlanFacts(), MOVE, TODAY)


def test_ac15_reconcile_updates_the_link_of_pending_tasks_only():
    new = catalog(tpl("pedir", link=AppLink.BUDGET), tpl("furgo", link=AppLink.BUDGET), version=2)
    pending = replace(item("pedir"), app_link=None)  # versión 1 del catálogo: sin enlace
    done = replace(item("furgo", status=ItemStatus.DONE), app_link=AppLink.BOX_ESTIMATE)
    result = run([pending, done], new)
    assert [u.item_id for u in result.updates] == [pending.id]
    assert result.updates[0].draft.app_link is AppLink.BUDGET
    assert result.creates == () and result.removes == ()


def test_ac15_skipped_and_custom_tasks_are_never_touched():
    new = catalog(tpl("pedir", link=AppLink.BUDGET), version=2)
    skipped = replace(item("pedir", status=ItemStatus.SKIPPED), app_link=None)
    custom = item(None, custom=True)
    result = run([skipped, custom], new)
    assert (result.updates, result.removes) == ((), ())
    assert result.kept == 1  # solo cuenta lo que viene de plantilla


def test_ac15_after_applying_the_update_a_second_reconcile_changes_nothing():
    new = catalog(tpl("pedir", link=AppLink.BUDGET), version=2)
    pending = replace(item("pedir"), app_link=AppLink.BOX_ESTIMATE)
    first = run([pending], new)
    assert len(first.updates) == 1
    applied = apply_result([pending], first)
    assert applied[0].app_link is AppLink.BUDGET
    again = run(applied, new)
    assert (again.updates, again.creates, again.removes) == ((), (), ())


def test_the_committed_task_catalog_v2_links_exactly_the_decided_tasks():
    tasks = {t.id: t for t in JsonTaskCatalog().get_catalog().tasks}
    assert JsonTaskCatalog().get_catalog().version == 2
    assert tasks["pedir-presupuestos-empresas"].app_link is AppLink.BUDGET
    assert tasks["reservar-furgoneta"].app_link is AppLink.BUDGET
    assert tasks["comprar-material-embalaje"].app_link is AppLink.BOX_ESTIMATE  # conserva el suyo
    assert {i for i, t in tasks.items() if t.app_link is AppLink.BUDGET} == {
        "pedir-presupuestos-empresas",
        "reservar-furgoneta",
    }
    assert {i for i, t in tasks.items() if t.app_link is AppLink.BOX_ESTIMATE} >= {
        "comprar-material-embalaje"
    }
