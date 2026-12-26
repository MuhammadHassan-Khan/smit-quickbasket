# Plan: Help center knowledge base (RAG)

- Spec: specs/04-knowledge-base/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
One new module, `copilot/knowledge.py`, holds the four contract functions from TECH-REQUIREMENTS-PHASE-2 section 4: load the 20 pages as documents, split them at `## ` headings (max 800 chars, small overlap), push every chunk with its embedding into one collection, and search it with a cutoff. The client object is always **passed in** (never created here): tests pass the in-memory Qdrant fake, production passes `get_vector_client()` — which, per AGENTS.md 13a, returns a Pinecone index when `PINECONE_API_KEY` is set and falls back to the local Qdrant folder when it is not (K4-b keeps working offline). Two private helpers hide the one branch: Qdrant methods for `QdrantClient`, Pinecone methods otherwise. The `rebuild-index` CLI command prints the counts; a small `search` CLI command supports the "try it by hand" list. `MIN_SCORE` is read from the settings by the CLI and passed in — `knowledge.py` itself only ever receives numbers.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/knowledge.py` | New | load, split, build_index, HelpSearch (K1–K8) |
| `copilot/config.py` | Changed | `get_vector_client()` returns Pinecone when `PINECONE_API_KEY` is set, local Qdrant folder otherwise (13a, K4) |
| `copilot/cli.py` | Changed | adds `rebuild-index` and `search` commands (Phase 1 names untouched) |
| `.env.example` | Changed | adds `PINECONE_HOST` (offline construction of the index handle; no key in git) |
| `tests/test_knowledge.py` | New | one test per acceptance criterion K1-a … K8-a |
| `tests/test_setup_phase2.py` | Changed | the two `get_vector_client` tests follow the Pinecone behaviour (13a) |

## 3. Data
One chunk = one text plus its metadata, embedded as a list of numbers.

```json
{
  "id": "03-delivery-times-and-fees.md:Delivery fee:1",
  "text": "The delivery fee is Rs 150 per order. Delivery is free when the items in your order cost Rs 5,000 or more.",
  "file": "03-delivery-times-and-fees.md",
  "title": "Delivery times and fees",
  "heading": "Delivery fee",
  "source": "Delivery times and fees › Delivery fee"
}
```

- Stored in the collection named in the settings (`QDRANT_COLLECTION` / `PINECONE_INDEX`), vector size `EMBEDDING_DIM` (768 in production, 64 with the fake embeddings in tests).
- The collection holds only help-page chunks. Nothing else is ever written to it.
- Rebuild deletes the whole collection first, so IDs never collide and running twice gives the same counts (K5-b).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_help_pages(folder="data/help")` | folder | list of Documents, metadata `file`, `title` (from `# ` heading) | K1 |
| `split_pages(pages, max_chars=800)` | pages | chunk Documents, metadata `file`, `title`, `heading`, `source` = `Title › Heading` | K2 |
| `build_index(client, embeddings, collection="quickbasket_help", folder="data/help")` | client, embeddings | `{"pages": int, "chunks": int}`; deletes + recreates the collection | K3, K4, K5 |
| `HelpSearch(client, embeddings, collection="quickbasket_help", min_score=0.6)` | client, embeddings | object with `.search(query)` | K6, K7 |
| `HelpSearch.search(query)` | text | `{"found": bool, "results": [{"text","source","file","score"}], "error": str\|None}`; ≤3 best first; `found=False` + empty results below cutoff; clear `error`, no crash when storage unreachable | K6, K7, K8 |
| `_upsert(...)` / `_query(...)` (private) | client + vectors | branch: `QdrantClient` → qdrant methods, else Pinecone `upsert`/`query` | K3, K4, 13a |
| `copilot.cli` → `rebuild-index` | — | prints `pages: N, chunks: N` (runs `build_index` with `get_vector_client()` + `get_embeddings()`) | K5 |
| `copilot.cli` → `search "question"` | — | prints found / results with source and score (uses `MIN_SCORE` from settings) | K6, K7 |
| `config.get_vector_client()` (changed) | — | Pinecone index when `PINECONE_API_KEY` set (`PINECONE_HOST` for offline construction), local Qdrant folder otherwise | K4, 13a |

Middleware order: none in this feature (no agent yet). The middleware chain belongs to Feature 5 and is written into that plan.

## 5. Screens
None — this feature is terminal only. What the user sees:

```
> python -m copilot.cli rebuild-index
pages: 20, chunks: 58

> python -m copilot.cli search "How much is the delivery fee?"
[0.91] Delivery times and fees › Delivery fee — The delivery fee is Rs 150 per order...
```

(Exact chunk count comes from the real split; the number above is an example.)

## 6. Test plan
All in `tests/test_knowledge.py` with `fake_embeddings()` and `memory_qdrant()` only — no key, no network, Wi-Fi off.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_K1a_help_pages_load_with_titles` | K1-a | tests/test_knowledge.py |
| `test_K1b_page_stays_one_document` | K1-b | tests/test_knowledge.py |
| `test_K2a_short_section_is_one_chunk` | K2-a | tests/test_knowledge.py |
| `test_K2b_section_of_exactly_800_chars_is_one_chunk` | K2-b | tests/test_knowledge.py |
| `test_K2c_section_of_801_chars_is_split_with_overlap` | K2-c | tests/test_knowledge.py |
| `test_K2d_chunk_keeps_source` | K2-d | tests/test_knowledge.py |
| `test_K3a_same_model_embeds_pages_and_questions` | K3-a | tests/test_knowledge.py |
| `test_K3b_question_finds_its_page` | K3-b | tests/test_knowledge.py |
| `test_K4a_built_chunks_are_found_again` | K4-a | tests/test_knowledge.py |
| `test_K4b_local_folder_works_without_cloud` | K4-b | tests/test_setup_phase2.py + tests/test_knowledge.py |
| `test_K5a_rebuild_prints_page_and_chunk_counts` | K5-a | tests/test_knowledge.py |
| `test_K5b_rebuild_twice_gives_same_counts` | K5-b | tests/test_knowledge.py |
| `test_K6a_search_returns_best_chunk_first_with_source` | K6-a | tests/test_knowledge.py |
| `test_K6b_search_returns_at_most_three` | K6-b | tests/test_knowledge.py |
| `test_K7a_score_at_cutoff_is_found` | K7-a | tests/test_knowledge.py |
| `test_K7b_score_below_cutoff_is_not_found` | K7-b | tests/test_knowledge.py |
| `test_K7c_question_not_in_help_center_is_not_found` | K7-c | tests/test_knowledge.py |
| `test_K8a_unreachable_storage_is_a_clear_error` | K8-a | tests/test_knowledge.py |
| `test_P3_vector_client_uses_pinecone_when_key_set` (updated) | 13a, K4 | tests/test_setup_phase2.py |
| `test_P3_vector_client_falls_back_to_local_folder` (updated) | 13a, K4-b | tests/test_setup_phase2.py |

Limit tests sit at, below and above the boundary: 799 / 800 / 801 characters (K2), score 0.60 / 0.59 (K7).

## 7. Risks
- **Score scale:** Pinecone cosine scores are not identical to Qdrant's; `MIN_SCORE=0.6` was the given default and is tuned in the local `.env` (now `0.7`, after the real scores: the Lahore question peaked at 0.68, good answers at 0.71+). `.env.example` keeps the given 0.6. Feature 8 re-tunes it with E1. Watch: search saying "not found" for good questions.
- **Offline construction:** `Pinecone.Index(name, host=…)` must not hit the network, or the setup tests break. Watch: the updated P3 test fails with the Wi-Fi off — then the client is built lazily instead.
- **Fake-embedding scores:** exact text scores ≈ 1, unrelated text scores low — if a K7 boundary test is flaky, check the fake's output before touching the cutoff.
- **Rate limits:** rebuilding with real Gemini embeddings can 429; only "try it" and evals use real keys, tests never do.
- **Free Pinecone tier pauses** after inactivity → K8 must show the clear message, and `rebuild-index` is the documented fix.
- **Chunk count is data-dependent:** K5-a asserts `pages: 20` and `chunks > 0`, never a hard-coded chunk number.

## 8. Deviation note (AGENTS.md 13a)
The brief says Qdrant cloud; production storage is Pinecone (`PINECONE_API_KEY`, `PINECONE_INDEX`, `PINECONE_HOST`). Contract names, function signatures and the local-folder fallback are unchanged; tests still only see `memory_qdrant()`. Lead approval pending — recorded in spec §7.
