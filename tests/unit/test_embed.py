"""Unit tests for the Day 12 embedding engine."""

import math

import httpx
import pytest

from a11ycoach.ingest.embed import (
    ApiEmbedder,
    EmbeddingError,
    FakeEmbedder,
    TokenPace,
    cosine,
    fit,
)


def test_fit_normalizes_vector():
    vector = fit([3.0, 4.0], 2)

    assert vector == pytest.approx([0.6, 0.8])
    assert math.sqrt(sum(x * x for x in vector)) == pytest.approx(1.0)


def test_fit_truncates_vector():
    vector = fit([3.0, 4.0, 100.0], 2)

    assert len(vector) == 2
    assert vector == pytest.approx([0.6, 0.8])


def test_fit_rejects_short_vector():
    with pytest.raises(EmbeddingError):
        fit([1.0, 2.0], 3)


def test_cosine_similarity():
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


async def test_fake_embedder_is_deterministic():
    embedder = FakeEmbedder(dims=64)

    first = await embedder.embed(["keyboard accessibility"])
    second = await embedder.embed(["keyboard accessibility"])

    assert first == second
    assert len(first[0]) == 64
    assert embedder.calls == 2


async def test_fake_embedder_empty_text():
    embedder = FakeEmbedder(dims=8)

    vectors = await embedder.embed([""])

    assert len(vectors[0]) == 8
    assert vectors[0] == [1.0] + [0.0] * 7


async def test_api_embedder_batches():
    def handler(request):
        import json

        body = json.loads(request.content)

        return httpx.Response(
            200,
            json={
                "data": [{"index": i, "embedding": [3.0, 4.0]} for i in range(len(body["input"]))]
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://example.test",
    ) as client:
        embedder = ApiEmbedder(
            "https://example.test",
            "test-key",
            "test-model",
            2,
            batch=2,
            client=client,
        )

        vectors = await embedder.embed(["one", "two", "three"])

        assert len(vectors) == 3
        assert embedder.requests == 2
        assert vectors[0] == pytest.approx([0.6, 0.8])


async def test_api_embedder_retries():
    attempts = 0
    delays = []

    async def fake_sleep(seconds):
        delays.append(seconds)

    def handler(request):
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            return httpx.Response(429, headers={"retry-after": "1"})

        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]},
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://example.test",
    ) as client:
        embedder = ApiEmbedder(
            "https://example.test",
            "test-key",
            "test-model",
            2,
            client=client,
            sleep=fake_sleep,
        )

        vectors = await embedder.embed(["accessibility"])

        assert vectors == [[1.0, 0.0]]
        assert attempts == 2
        assert delays == [1.0]


async def test_api_embedder_permanent_error():
    def handler(request):
        return httpx.Response(401, text="Unauthorized")

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://example.test",
    ) as client:
        embedder = ApiEmbedder(
            "https://example.test",
            "test-key",
            "test-model",
            2,
            client=client,
        )

        with pytest.raises(EmbeddingError) as error:
            await embedder.embed(["accessibility"])

        assert error.value.status == 401
        assert embedder.requests == 1


async def test_api_embedder_falls_back_to_single_requests():
    def handler(request):
        import json

        body = json.loads(request.content)

        if len(body["input"]) > 1:
            return httpx.Response(400, text="Batch not supported")

        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]},
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://example.test",
    ) as client:
        embedder = ApiEmbedder(
            "https://example.test",
            "test-key",
            "test-model",
            2,
            batch=16,
            client=client,
        )

        vectors = await embedder.embed(["one", "two"])

        assert len(vectors) == 2
        assert embedder.batch == 1
        assert embedder.requests == 3


async def test_token_pace():
    now = 0.0
    delays = []

    def fake_clock():
        return now

    async def fake_sleep(seconds):
        nonlocal now
        delays.append(seconds)
        now += seconds

    pace = TokenPace(
        per_minute=60,
        clock=fake_clock,
        sleep=fake_sleep,
    )

    await pace.wait(10)
    await pace.wait(10)

    assert delays == pytest.approx([10.0])
