"""Cut every parsed document into chunks and store them in the chunks table.

Safe to stop and run again: documents that already have chunks
of the selected strategy are skipped unless --rebuild is used.
"""

import argparse
import asyncio
import sys
import time

from a11ycoach.config import get_settings
from a11ycoach.db.chunks import ChunkRepository
from a11ycoach.db.session import make_engine, make_sessionmaker
from a11ycoach.ingest.chunk import STRATEGIES, chunk_pages


async def main_async(args: argparse.Namespace) -> int:
    settings = get_settings()
    strategy = args.strategy or settings.chunk_strategy
    size = args.tokens or settings.chunk_tokens
    overlap = settings.chunk_overlap if args.overlap is None else args.overlap

    engine = make_engine(settings)
    started, documents, chunks = time.perf_counter(), 0, 0

    try:
        async with make_sessionmaker(engine)() as session:
            repo = ChunkRepository(session)

            pending = await repo.todo(
                strategy,
                rebuild=args.rebuild,
            )

            print(
                f"{strategy}: {len(pending)} documents pending",
                flush=True,
            )

            for index, document in enumerate(pending, start=1):
                print(
                    f"[{index}/{len(pending)}] Processing document {document.id}",
                    flush=True,
                )

                pages = await repo.pages(document.id)

                print(
                    f"  Loaded {len(pages)} pages",
                    flush=True,
                )

                pieces = chunk_pages(
                    pages,
                    strategy,
                    size,
                    overlap,
                )

                print(
                    f"  Generated {len(pieces)} pieces. Saving...",
                    flush=True,
                )

                saved = await repo.replace(
                    document,
                    strategy,
                    pieces,
                )

                chunks += saved
                documents += 1

                print(
                    f"  Saved {saved} chunks | Total: {chunks}",
                    flush=True,
                )

    finally:
        await engine.dispose()

    seconds = time.perf_counter() - started

    print(f"{strategy}: {documents} document(s) -> {chunks} chunk(s) in {seconds:.1f} s")

    if not documents:
        print("Nothing to do: every document has chunks of this strategy. --rebuild cuts again.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])

    parser.add_argument(
        "--strategy",
        choices=sorted(STRATEGIES),
    )

    parser.add_argument(
        "--tokens",
        type=int,
        help="chunk size in tokens (default: CHUNK_TOKENS)",
    )

    parser.add_argument(
        "--overlap",
        type=int,
        help="overlap in tokens (fixed strategy)",
    )

    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="cut every document again",
    )

    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
