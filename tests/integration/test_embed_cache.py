"""Embedding cache tests against a real PostgreSQL database."""

import math

import pytest
from sqlalchemy import select

from a11ycoach.config import Settings
from a11ycoach.db.chunks import ChunkRepository
from a11ycoach.db.models import Document, EmbeddingCache, Page
from a11ycoach.db.session import make_engine, make_sessionmaker
from a11ycoach.ingest.chunk import Piece
from a11ycoach.ingest.embed import (
    FakeEmbedder,
    cache_counts,
    embed_chunks,
    missing,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def embed_world(database_url):
    settings = Settings(
        app_env="ci",
        database_url=database_url,
        _env_file=None,
    )

    engine = make_engine(settings)
    sessionmaker = make_sessionmaker(engine)

    try:
        async with sessionmaker() as session:
            await session.execute(EmbeddingCache.__table__.delete())
            await session.execute(Document.__table__.delete())
            await session.commit()

            document = Document(
                external_id="embed-test-001",
                title="Accessibility embedding test",
                source_url="https://example.test/accessibility",
                licence="CC BY 4.0",
                doc_type="html",
                sha256="e" * 64,
                metadata_={
                    "criterion_id": "1.4.3",
                    "level": "AA",
                },
            )

            session.add(document)
            await session.flush()

            session.add(
                Page(
                    document_id=document.id,
                    page_no=1,
                    text="Accessibility and contrast requirements.",
                    headings=["Accessibility"],
                )
            )

            await session.commit()

            pieces = [
                Piece(
                    ordinal=0,
                    kind="parent",
                    text="Complete accessibility section.",
                    page_no=1,
                    page_end=1,
                    headings=["Accessibility"],
                ),
                Piece(
                    ordinal=1,
                    kind="text",
                    text="Normal text requires 4.5:1 contrast.",
                    page_no=1,
                    page_end=1,
                    headings=["Accessibility"],
                    parent=0,
                ),
                Piece(
                    ordinal=2,
                    kind="text",
                    text="Keyboard navigation must be accessible.",
                    page_no=1,
                    page_end=1,
                    headings=["Accessibility"],
                    parent=0,
                ),
                Piece(
                    ordinal=3,
                    kind="text",
                    text="Normal text requires 4.5:1 contrast.",
                    page_no=1,
                    page_end=1,
                    headings=["Accessibility"],
                    parent=0,
                ),
            ]

            repo = ChunkRepository(session)

            await repo.replace(document, "structure", pieces)

            yield session

    finally:
        await engine.dispose()


async def test_embeddings_are_cached(embed_world):
    session = embed_world
    embedder = FakeEmbedder(model="fake-model-a", dims=64)

    before = await cache_counts(session, embedder, "structure")

    assert before == {
        "texts": 2,
        "cached": 0,
        "missing": 2,
    }

    result = await embed_chunks(
        session,
        embedder,
        "structure",
        batch=16,
    )

    assert result["embedded"] == 2
    assert result["batches"] == 1
    assert result["tokens"] > 0

    rows = list(await session.scalars(select(EmbeddingCache)))

    assert len(rows) == 2

    for row in rows:
        assert row.model == "fake-model-a"
        assert row.dims == 64
        assert len(row.vector) == 64
        assert len(row.sha256) == 64

        norm = math.sqrt(sum(x * x for x in row.vector))

        assert norm == pytest.approx(1.0, abs=1e-6)

    after = await cache_counts(session, embedder, "structure")

    assert after == {
        "texts": 2,
        "cached": 2,
        "missing": 0,
    }


async def test_second_run_reuses_cache(embed_world):
    session = embed_world
    embedder = FakeEmbedder(model="fake-model-a", dims=64)

    first = await embed_chunks(
        session,
        embedder,
        "structure",
    )

    assert first["embedded"] == 2

    calls_before = embedder.calls

    second = await embed_chunks(
        session,
        embedder,
        "structure",
    )

    assert second == {
        "embedded": 0,
        "tokens": 0,
        "batches": 0,
    }

    assert embedder.calls == calls_before

    assert await missing(session, embedder, "structure") == []


async def test_models_and_dimensions_have_separate_caches(embed_world):
    session = embed_world

    first = FakeEmbedder(model="fake-model-a", dims=64)
    second = FakeEmbedder(model="fake-model-b", dims=64)
    smaller = FakeEmbedder(model="fake-model-a", dims=32)

    first_result = await embed_chunks(
        session,
        first,
        "structure",
    )

    second_result = await embed_chunks(
        session,
        second,
        "structure",
    )

    smaller_result = await embed_chunks(
        session,
        smaller,
        "structure",
    )

    assert first_result["embedded"] == 2
    assert second_result["embedded"] == 2
    assert smaller_result["embedded"] == 2

    rows = list(await session.scalars(select(EmbeddingCache)))

    assert len(rows) == 6

    combinations = {(row.model, row.dims) for row in rows}

    assert combinations == {
        ("fake-model-a", 64),
        ("fake-model-b", 64),
        ("fake-model-a", 32),
    }

    for row in rows:
        assert len(row.vector) == row.dims

    for embedder in (first, second, smaller):
        counts = await cache_counts(
            session,
            embedder,
            "structure",
        )

        assert counts["cached"] == 2
        assert counts["missing"] == 0
