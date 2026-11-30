"""Unit tests for fixed and structure-aware document chunking."""

import hashlib

import pytest

from a11ycoach.ingest.chunk import (
    STRATEGIES,
    Piece,
    chunk_pages,
    split_blocks,
    split_long,
    tokens,
)


def test_token_estimation():
    assert tokens("abcd") == 1
    assert tokens("abcdefgh") == 2
    assert tokens("a" * 1600) == 400
    assert tokens("") == 1


def test_available_strategies():
    assert set(STRATEGIES) == {"fixed", "structure"}


def test_unknown_strategy():
    with pytest.raises(ValueError, match="unknown strategy"):
        chunk_pages([(1, "Accessibility", [])], "invalid")


def test_empty_document():
    assert chunk_pages([], "fixed") == []
    assert chunk_pages([], "structure") == []


def test_fixed_small_document():
    pages = [(1, "Accessibility makes websites usable for everyone.", [])]

    pieces = chunk_pages(pages, "fixed")

    assert len(pieces) == 1
    assert pieces[0].kind == "text"
    assert pieces[0].text == pages[0][1]
    assert pieces[0].page_no == 1
    assert pieces[0].page_end == 1


def test_fixed_chunk_size():
    text = "Accessible websites support keyboard navigation. " * 100

    pieces = chunk_pages([(1, text, [])], "fixed", 100, 20)

    assert len(pieces) > 1
    assert all(piece.tokens <= 100 for piece in pieces)


def test_fixed_overlap():
    text = "".join(f"{i:04d} " for i in range(200))

    pieces = chunk_pages([(1, text, [])], "fixed", 50, 20)

    assert len(pieces) > 1

    first_words = set(pieces[0].text.split())
    second_words = set(pieces[1].text.split())

    assert first_words & second_words


def test_fixed_invalid_overlap():
    with pytest.raises(ValueError, match="overlap"):
        chunk_pages([(1, "Accessibility", [])], "fixed", 100, 100)


def test_fixed_page_tracking():
    pages = [
        (1, "First page about accessibility.", []),
        (2, "Second page about keyboard navigation.", []),
    ]

    pieces = chunk_pages(pages, "fixed", 400, 60)

    assert len(pieces) == 1
    assert pieces[0].page_no == 1
    assert pieces[0].page_end == 2


def test_structure_heading_paths():
    text = (
        "# Accessibility\n\n"
        "Accessibility helps everyone.\n\n"
        "## Keyboard navigation\n\n"
        "Users must be able to navigate using a keyboard."
    )

    pieces = chunk_pages([(1, text, [])], "structure")

    paths = [piece.headings for piece in pieces]

    assert ["Accessibility"] in paths
    assert ["Accessibility", "Keyboard navigation"] in paths


def test_structure_preserves_code():
    code = '```html\n<button aria-label="Close dialog">\n    X\n</button>\n```'

    pieces = chunk_pages([(1, code, [])], "structure")

    assert len(pieces) == 1
    assert pieces[0].kind == "code"
    assert pieces[0].text == code


def test_structure_preserves_table():
    table = (
        "| Text type | Contrast ratio |\n"
        "| --- | --- |\n"
        "| Normal text | 4.5:1 |\n"
        "| Large text | 3:1 |"
    )

    pieces = chunk_pages([(1, table, [])], "structure")

    assert len(pieces) == 1
    assert pieces[0].kind == "table"
    assert pieces[0].text == table


def test_split_blocks_list():
    text = (
        "- Provide alternative text\n- Support keyboard navigation\n- Maintain sufficient contrast"
    )

    blocks, in_code = split_blocks(text)

    assert len(blocks) == 1
    assert blocks[0][0] == "list"
    assert blocks[0][1] == text
    assert in_code is False


def test_split_long_paragraph():
    text = "Keyboard navigation improves accessibility. " * 100

    parts = split_long(text, 100)

    assert len(parts) > 1
    assert all(tokens(part) <= 100 for part in parts)


def test_structure_parent_child_relationship():
    text = (
        "# Accessibility\n\n"
        + "Keyboard navigation is important. " * 40
        + "\n\n"
        + "Alternative text describes images. " * 40
    )

    pieces = chunk_pages([(1, text, [])], "structure", 100)

    parents = [piece for piece in pieces if piece.kind == "parent"]
    children = [piece for piece in pieces if piece.parent is not None]

    assert parents
    assert children

    parent_ordinals = {piece.ordinal for piece in parents}

    for child in children:
        assert child.parent in parent_ordinals
        assert child.parent < child.ordinal

    assert [piece.ordinal for piece in pieces] == list(range(len(pieces)))


def test_piece_sha256():
    text = "Accessible web content"

    piece = Piece(
        ordinal=0,
        kind="text",
        text=text,
        page_no=1,
        page_end=1,
    )

    expected = hashlib.sha256(text.encode("utf-8")).hexdigest()

    assert piece.sha256 == expected
    assert len(piece.sha256) == 64
    assert piece.tokens == tokens(text)
