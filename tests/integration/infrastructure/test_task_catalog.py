"""Spec 09 CA-12: el catálogo REAL del repo pasa la validación (se ejecuta en el CI)."""

import json
import re
from collections import Counter

import pytest

from moveeasy.domain.planner import PHASE_RANGES, Phase
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource
from moveeasy.infrastructure.planner_catalog import (
    DEFAULT_TASK_CATALOG_PATH,
    JsonTaskCatalog,
    TaskCatalogLoadError,
)


@pytest.fixture(scope="module")
def catalog():
    return JsonTaskCatalog().get_catalog()


def test_ca12_the_real_catalog_loads_and_is_valid(catalog):
    assert catalog.version == 2 and len(catalog.tasks) == 44  # v2: app_link budget (spec 11)


def test_ca12_every_phase_has_tasks_and_offsets_fit_their_phase(catalog):
    counts = Counter(t.phase for t in catalog.tasks)
    assert set(counts) == set(Phase)
    for t in catalog.tasks:
        low, high = PHASE_RANGES[t.phase]
        assert low <= t.offset_days <= high, t.id


def test_ca12_guide_topics_exist_in_the_rag_corpus(catalog):
    ids = {d.document_id for d in FileKnowledgeSource().load_all()}
    used = {t.guide_topic for t in catalog.tasks if t.guide_topic}
    assert used and used <= ids


def test_sort_order_is_unique_so_ordering_is_total(catalog):
    orders = [t.sort_order for t in catalog.tasks]
    assert len(orders) == len(set(orders))


def test_d7_texts_state_no_concrete_legal_deadlines(catalog):
    """Descripciones sin plazos legales numéricos («en 30 días», «tres meses»…)."""
    deadline = re.compile(
        r"\b(\d+|un|dos|tres|cuatro|cinco|seis|diez|quince|treinta)\s+(días|meses|semanas|horas)\b",
        re.I,
    )
    for t in catalog.tasks:
        assert not deadline.search(t.description), t.id


def test_the_seed_tasks_from_annex_a_are_all_present(catalog):
    ids = {t.id for t in catalog.tasks}
    for expected in ("fijar-fecha-y-modalidad", "proteccion-fragiles", "valorar-ayuda-extra",
                     "etiquetar-cajas", "recuperar-fianza", "caja-de-supervivencia"):  # fmt: skip
        assert expected in ids


def test_app_links_point_to_the_labels_and_estimate_screens(catalog):
    links = {t.id: t.app_link.value for t in catalog.tasks if t.app_link}
    assert links["etiquetar-cajas"] == "box_labels"
    assert links["comprar-material-embalaje"] == "box_estimate"
    assert links["proteccion-fragiles"] == "box_estimate"


def test_a_broken_catalog_file_aborts_loading_with_a_message_naming_the_task(tmp_path):
    raw = json.loads(DEFAULT_TASK_CATALOG_PATH.read_text("utf-8"))
    raw["tasks"][3]["offset_days"] = 99
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), "utf-8")
    with pytest.raises(TaskCatalogLoadError, match="pedir-presupuestos-empresas"):
        JsonTaskCatalog(bad)


def test_case19_unknown_guide_topic_in_the_file_aborts_loading(tmp_path):
    raw = json.loads(DEFAULT_TASK_CATALOG_PATH.read_text("utf-8"))
    raw["tasks"][0]["guide_topic"] = "guia-inexistente"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), "utf-8")
    with pytest.raises(TaskCatalogLoadError, match="guide_topic"):
        JsonTaskCatalog(bad)


def test_missing_or_non_json_files_abort_loading(tmp_path):
    with pytest.raises(TaskCatalogLoadError):
        JsonTaskCatalog(tmp_path / "no-existe.json")
    notjson = tmp_path / "x.json"
    notjson.write_text("{no es json", "utf-8")
    with pytest.raises(TaskCatalogLoadError):
        JsonTaskCatalog(notjson)
