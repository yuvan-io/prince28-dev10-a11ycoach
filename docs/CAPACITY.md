# A11yCoach Capacity Planning

## Objective

Estimate the processing cost and database storage required for the A11yCoach accessibility knowledge base.

## Full target

The planned corpus contains at least 1,500 pages of WCAG guidelines, Understanding documents, techniques, failures and WAI-ARIA patterns.

The application will use PostgreSQL with pgvector to store and retrieve document embeddings.

## Capacity estimates

<!-- generated:start -->
| Metric | Estimate |
|---|---:|
| Planned pages | 1,500 |
| Estimated raw tokens per page | 1,407 |
| Projected raw tokens | 2,110,295 |
| Assumed tokens per chunk | 500 |
| Projected chunks | 4,221 |
| Assumed embedding dimensions | 1,536 |
| Raw vector payload | 24.73 MiB |
| 10x raw vector payload | 247.32 MiB |

**Method:** Approximately four characters per token.
One 1,536-dimensional float32 embedding occupies 6,144 bytes.
Actual vector storage will be higher due to row/index overhead.
Chunk overlap, text cleaning, metadata and indexes are excluded.

**Embedding cost:** Not priced because a provider, model,
price per million tokens and INR exchange rate have not
yet been selected or verified.
<!-- generated:end -->

## Conclusions

### Embedding cost

The full target of 1,500 pages is estimated to contain 2,110,295 raw tokens and produce approximately 4,221 chunks.

Assuming an embedding price of USD 0.02 per million tokens and an exchange rate of INR 90 per USD, the estimated one-time embedding cost is approximately INR 3.80.

These are illustrative pricing assumptions and must be verified before purchasing API usage.

### Database storage

The estimated raw vector payload for the full corpus is 24.73 MiB. The estimated raw text equivalent is approximately 8.05 MiB.

The combined planning estimate is approximately 32.78 MiB, excluding indexes, metadata, PostgreSQL overhead and chunk overlap.

The actual PostgreSQL storage limit must be checked in the hosting provider's dashboard before confirming that the full corpus fits.

### Least certain estimate

The token and chunk counts are the least certain estimates because they are calculated from raw HTML characters rather than cleaned document text.

After implementing HTML cleaning, measure the actual token counts using the selected embedding model's tokenizer and record the actual number of chunks produced.

### Tenfold growth

Increasing the corpus to 15,000 pages would produce approximately 21.1 million raw tokens and 42,210 chunks.

The estimated raw vector payload would increase to 247.32 MiB, with an illustrative embedding cost of approximately INR 38.

Database capacity, vector indexes and retrieval performance should be reassessed before expanding to this scale.

### Key finding

The initial corpus is relatively small. Under the current assumptions, embedding costs are low, while database storage, indexing and retrieval performance require more careful capacity planning.

## Vectors (Day 12)

<!-- vectors:start -->
Measured today: 833 chunks from 497 pages = 1.7 chunks per page, 187,090 tokens.

| | Today | Full target (1,500 pages) |
|---|---|---|
| Chunks | 833 | 2,514 |
| Vectors at 768 numbers | 2.6 MB | 7.7 MB |
| The same at 3072 numbers | 10.2 MB | 30.9 MB |
| The same at 256 numbers | 0.9 MB | 2.6 MB |
| Embedding everything once, list price | Rs 2.67 | Rs 8.05 |

Rule: memory = chunks x numbers per vector x 4 bytes. Allow the same again for the index.
For 1,000,000 chunks at 768 numbers: 3.1 GB of vectors.
<!-- vectors:end -->
### Day 12 — Updated capacity conclusions

The Day 12 capacity report uses actual structure-aware chunk measurements instead of raw HTML estimates.

- Current corpus: 497 pages, 833 searchable chunks and 187,090 estimated tokens.
- Average chunks per page: approximately 1.68.
- Selected embedding model: gemini-embedding-001.
- Selected dimensions: 768.
- Full corpus target: 1,500 pages.
- Projected searchable chunks: 2,514.
- Projected raw vector storage: 7.7 MB.
- Estimated vector and index storage: 15.4 MB.
- Estimated one-time embedding cost: INR 8.05.

Compared with the Day 6 projections, the estimated chunk count decreased by approximately 40.4%, and the estimated raw vector storage decreased by approximately 70.2%.

The selected 768-dimensional configuration achieved 100% Hit@5 and 0.78 MRR on the Day 12 retrieval evaluation dataset.

The Day 12 measurements supersede the initial Day 6 assumptions for current capacity planning.

The embedding price of USD 0.15 per million tokens and exchange rate of INR 95 per USD are planning assumptions, not verified current prices or actual charges.

The index storage estimate must be validated after implementing pgvector indexing. PostgreSQL row overhead, metadata, text storage and other database requirements must also be considered.
