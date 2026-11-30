"""Chunk storage tests against a real PostgreSQL database."""

import pytest
from sqlalchemy import func, select

from a11ycoach.config import Settings
from a11ycoach.db.chunks import ChunkRepository
from a11ycoach.db.models import Chunk, Document, Page
from a11ycoach.db.session import make_engine, make_sessionmaker
from a11ycoach.ingest.chunk import Piece, chunk_pages

pytestmark = pytest.mark.integration


@pytest.fixture
async def chunk_world(database_url):
    settings = Settings(
        app_env="ci",
        database_url=database_url,
        _env_file=None,
    )

    engine = make_engine(settings)
    sessionmaker = make_sessionmaker(engine)

    try:
        async with sessionmaker() as session:
            await session.execute(Document.__table__.delete())
            await session.commit()

            document = Document(
                external_id="chunk-test-001",
                title="Contrast requirements",
                source_url="https://example.test/contrast",
                licence="CC BY 4.0",
                doc_type="html",
                sha256="a" * 64,
                metadata_={
                    "criterion_id": "1.4.3",
                    "level": "AA",
                    "summary": "A test document",
                    "parser": "test",
                    "pages": 1,
                },
            )

            session.add(document)
            await session.flush()

            session.add(
                Page(
                    document_id=document.id,
                    page_no=1,
                    text=(
                        "# Contrast\n\n"
                        "Normal text requires 4.5:1 contrast. "
                        "Large text requires 3:1 contrast."
                    ),
                    headings=["Contrast"],
                )
            )

            await session.commit()

            yield session, document, ChunkRepository(session)

    finally:
        await engine.dispose()


async def test_chunks_are_saved_with_page_and_metadata(chunk_world):
    session, document, repo = chunk_world

    pages = await repo.pages(document.id)
    pieces = chunk_pages(pages, "structure", 400, 60)

    saved = await repo.replace(document, "structure", pieces)

    assert saved > 0
    assert await repo.exists(document.id, "structure")

    chunks = list(await session.scalars(select(Chunk)))

    assert chunks

    for chunk in chunks:
        assert chunk.document_id == document.id
        assert chunk.page_no == 1
        assert chunk.page_end == 1
        assert chunk.metadata_["criterion_id"] == "1.4.3"
        assert chunk.metadata_["level"] == "AA"
        assert chunk.metadata_["doc_type"] == "html"
        assert "summary" not in chunk.metadata_
        assert "parser" not in chunk.metadata_
        assert "pages" not in chunk.metadata_
        assert chunk.tokens > 0
        assert len(chunk.sha256) == 64


async def test_replacing_chunks_does_not_create_duplicates(chunk_world):
    session, document, repo = chunk_world

    pages = await repo.pages(document.id)
    pieces = chunk_pages(pages, "structure", 400, 60)

    await repo.replace(document, "structure", pieces)

    before = await session.scalar(select(func.count()).select_from(Chunk))

    await repo.replace(document, "structure", pieces)

    after = await session.scalar(select(func.count()).select_from(Chunk))

    assert before == after
    assert after == len(pieces)

    fixed = chunk_pages(pages, "fixed", 400, 60)

    await repo.replace(document, "fixed", fixed)

    assert await repo.exists(document.id, "fixed")
    assert await repo.exists(document.id, "structure")

    assert await repo.todo("structure") == []
    assert await repo.todo("fixed") == []


async def test_parent_and_child_chunks_are_linked(chunk_world):
    session, document, repo = chunk_world

    pieces = [
        Piece(
            ordinal=0,
            kind="parent",
            text="Complete contrast section.",
            page_no=1,
            page_end=1,
            headings=["Contrast"],
        ),
        Piece(
            ordinal=1,
            kind="text",
            text="Normal text requires 4.5:1.",
            page_no=1,
            page_end=1,
            headings=["Contrast"],
            parent=0,
        ),
        Piece(
            ordinal=2,
            kind="text",
            text="Large text requires 3:1.",
            page_no=1,
            page_end=1,
            headings=["Contrast"],
            parent=0,
        ),
    ]

    saved = await repo.replace(document, "structure", pieces)

    assert saved == 2

    rows = list(await session.scalars(select(Chunk).order_by(Chunk.ordinal)))

    assert len(rows) == 3

    parent, first, second = rows

    assert parent.kind == "parent"
    assert parent.parent_id is None
    assert first.parent_id == parent.id
    assert second.parent_id == parent.id

    stats = await repo.stats("structure", 400)

    assert stats["chunks"] == 2
    assert stats["parents"] == 1


async def test_refresh_metadata_preserves_existing_chunks(chunk_world):
    session, document, repo = chunk_world

    pages = await repo.pages(document.id)
    pieces = chunk_pages(pages, "structure", 400, 60)

    await repo.replace(document, "structure", pieces)

    before = list(await session.scalars(select(Chunk)))

    original = {chunk.id: chunk.sha256 for chunk in before}

    document.metadata_ = {
        **document.metadata_,
        "topics": ["contrast", "accessibility"],
        "wcag_version": "2.2",
    }

    await session.commit()
    await repo.refresh_metadata(document)

    after = list(await session.scalars(select(Chunk)))

    assert {chunk.id: chunk.sha256 for chunk in after} == original

    for chunk in after:
        assert chunk.metadata_["topics"] == [
            "contrast",
            "accessibility",
        ]

        assert chunk.metadata_["wcag_version"] == "2.2"
