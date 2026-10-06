"""Calidad de los documentos de conocimiento versionados (spec 07a §8): se validan en el CI."""

import re

import pytest

from moveeasy.domain.knowledge import estimate_tokens, split_into_chunks
from moveeasy.infrastructure.knowledge_files import DEFAULT_KNOWLEDGE_DIR, FileKnowledgeSource

SUGGESTED_TOPICS = {
    "vajilla-y-cristaleria",
    "libros-y-papeles",
    "ropa-y-armarios",
    "electrodomesticos",
    "televisores-y-electronica",
    "cuadros-y-espejos",
    "colchones-y-muebles-desmontables",
    "plantas",
    "productos-de-limpieza-y-prohibidos",
    "objetos-fragiles-y-rotulado",
    "peso-maximo-por-caja",
    "materiales-de-embalaje",
    "como-etiquetar-las-cajas",
    "caja-de-supervivencia",
    "mudanza-con-ninos-y-mascotas",
    "dia-de-la-mudanza",
}


@pytest.fixture(scope="module")
def documents():
    return FileKnowledgeSource(DEFAULT_KNOWLEDGE_DIR).load_all()


def test_every_versioned_document_is_valid_and_ids_are_unique(documents):
    ids = [d.document_id for d in documents]
    assert (
        len(ids) == len(set(ids)) and 12 <= len(documents) <= 20
    )  # spec §8: MVP de 12-20 documentos


def test_the_suggested_topics_of_the_spec_are_covered(documents):
    assert SUGGESTED_TOPICS <= {d.document_id for d in documents}


def test_documents_are_original_content_with_a_stated_license_in_spanish(documents):
    for doc in documents:
        assert doc.license.startswith("Propia"), doc.document_id
        assert doc.language == "es" and doc.topics, doc.document_id
        assert not re.search(r"https?://", doc.body), doc.document_id  # nada copiado de webs ajenas


def test_every_chunk_fits_and_every_document_has_at_least_one(documents):
    for doc in documents:
        chunks = split_into_chunks(doc)
        assert chunks, doc.document_id
        assert all(estimate_tokens(c.text) <= 500 for c in chunks), doc.document_id


def test_the_chunk_count_stays_small_enough_for_exact_search(documents):
    total = sum(len(split_into_chunks(d)) for d in documents)
    assert 40 <= total <= 400  # unos cientos de chunks como mucho (D12: sin índice vectorial)


def test_documents_make_no_legal_medical_or_price_promises(documents):
    """RN-13 y RN-15: el contenido remite a profesionales y no inventa precios ni normativa."""
    for doc in documents:
        text = doc.body.lower()
        assert not re.search(r"\d+\s*(€|euros)", text), doc.document_id
        assert "ley " not in text and "real decreto" not in text, doc.document_id
