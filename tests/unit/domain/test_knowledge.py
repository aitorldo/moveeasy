"""Spec 07a §8 y §12.1: documentos de conocimiento y troceado (límites, solape, hash)."""

import pytest

from moveeasy.domain.knowledge import InvalidKnowledgeDocumentError as Invalid
from moveeasy.domain.knowledge import (
    KnowledgeDocument,
    estimate_tokens,
    split_into_chunks,
)

BODY = "# Vajilla\n\nEnvuelve cada plato por separado con papel de embalar y colócalos de canto.\n"


def doc(**overrides):
    base = {
        "document_id": "vajilla-y-cristaleria",
        "title": "Vajilla y cristalería",
        "source_ref": "data/knowledge/vajilla.md",
        "license": "propia",
        "language": "es",
        "topics": ("vajilla",),
        "body": BODY,
    }
    base.update(overrides)
    return KnowledgeDocument(**base)


def words(n: int, prefix: str = "palabra") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


# --- Validación ---------------------------------------------------------------------------------


def test_a_valid_document_has_a_stable_content_hash():
    assert doc().content_hash == doc().content_hash
    assert len(doc().content_hash) == 64


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"document_id": "Vajilla"}, "id"),
        ({"document_id": "a"}, "id"),
        ({"document_id": "con espacios"}, "id"),
        ({"title": "  "}, "title"),
        ({"source_ref": ""}, "source_ref"),
        ({"license": ""}, "license"),
        ({"language": "en"}, "language"),
        ({"topics": ()}, "topics"),
        ({"topics": ("a", " ")}, "topics"),
        ({"body": "corto"}, "body"),
        ({"body": "   \n  " * 20}, "body"),
    ],
)
def test_invalid_documents_name_the_field_without_the_content(change, message):
    with pytest.raises(Invalid, match=message) as error:
        doc(**change)
    assert BODY.strip() not in str(error.value)


def test_the_hash_changes_with_any_indexed_field_and_ignores_outer_whitespace():
    base = doc().content_hash
    assert doc(body=BODY + "Más texto sobre el embalaje de la vajilla fina.").content_hash != base
    assert doc(title="Otro título").content_hash != base
    assert doc(topics=("vajilla", "cristal")).content_hash != base
    assert doc(source_ref="otra/ruta.md").content_hash != base
    assert doc(body="\n\n" + BODY + "\n\n").content_hash == base


# --- Troceado ------------------------------------------------------------------------------------


def test_a_short_document_is_one_chunk_per_heading_section():
    body = (
        "# Cajas\n\nIntro de las cajas para la mudanza completa.\n\n"
        "## Pesos\n\nNo superes los quince kilos por caja.\n\n"
        "## Etiquetas\n\nRotula cada caja con la habitación de destino.\n"
    )
    chunks = split_into_chunks(doc(body=body))
    assert [c.section for c in chunks] == ["Cajas", "Cajas > Pesos", "Cajas > Etiquetas"]
    assert [c.index for c in chunks] == [0, 1, 2]
    assert chunks[1].text == "No superes los quince kilos por caja."


def test_text_before_the_first_heading_has_an_empty_section():
    body = (
        "Texto inicial suficientemente largo para el documento.\n\n"
        "# Título\n\nCuerpo con contenido suficiente."
    )
    chunks = split_into_chunks(doc(body=body))
    assert [c.section for c in chunks] == ["", "Título"]


def test_a_long_section_is_split_by_size_with_overlap_and_every_chunk_fits():
    paragraphs = "\n\n".join(words(120, f"p{i}x") for i in range(12))  # ~ 12 párrafos de ~700 chars
    chunks = split_into_chunks(doc(body=f"# Largo\n\n{paragraphs}"))
    assert len(chunks) > 3
    assert all(estimate_tokens(c.text) <= 500 for c in chunks)
    assert all(c.section == "Largo" for c in chunks)
    # solape: el comienzo de cada chunk repite el final del anterior
    for before, after in zip(chunks, chunks[1:], strict=False):
        tail = before.text.split()[-3:]
        assert all(w in after.text for w in tail)


def test_a_giant_paragraph_without_breaks_is_still_split():
    chunks = split_into_chunks(doc(body="# G\n\n" + words(3000)))
    assert len(chunks) >= 4 and all(estimate_tokens(c.text) <= 500 for c in chunks)


def test_every_word_of_the_document_appears_in_some_chunk():
    text = words(2500, "w")
    chunks = split_into_chunks(doc(body="# G\n\n" + text))
    joined = " ".join(c.text for c in chunks)
    assert all(f"w{i}" in joined for i in range(0, 2500, 97))


def test_chunking_is_deterministic():
    body = "# A\n\n" + words(1500) + "\n\n## B\n\n" + words(900)
    assert split_into_chunks(doc(body=body)) == split_into_chunks(doc(body=body))


def test_embedding_text_adds_title_and_section_as_context():
    chunk = split_into_chunks(
        doc(body="# Cajas\n\n## Pesos\n\nNo superes los quince kilos por caja.")
    )[0]
    assert chunk.embedding_text("Embalaje").startswith("Embalaje — Cajas > Pesos\n")
    assert (
        split_into_chunks(doc(body="Texto suelto bastante largo para este documento de prueba."))[
            0
        ].embedding_text("T")
        == "T\nTexto suelto bastante largo para este documento de prueba."
    )


def test_incoherent_limits_are_rejected():
    with pytest.raises(ValueError):
        split_into_chunks(doc(), target_tokens=100, max_tokens=50)
    with pytest.raises(ValueError):
        split_into_chunks(doc(), overlap_tokens=0)
