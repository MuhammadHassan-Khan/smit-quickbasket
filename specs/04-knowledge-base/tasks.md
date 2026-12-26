# Tasks: Help center knowledge base (RAG)

- Plan: specs/04-knowledge-base/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

## Tests first (red)

- [ ] 1 (K1, K2): write `test_K1a` … `test_K2d` in `tests/test_knowledge.py` (load + split, real help pages, 799/800/801 chars) | Files: tests/test_knowledge.py | Done when: `python -m pytest tests/test_knowledge.py -q` shows these tests failing, and no other test breaks
- [ ] 2 (K3, K4): add `test_K3a`, `test_K3b`, `test_K4a`, `test_K4b` (fake embeddings + in-memory Qdrant) | Files: tests/test_knowledge.py | Done when: they fail (red), suite still collects cleanly
- [ ] 3 (K5–K8): add `test_K5a` … `test_K8a` (rebuild counts, search order/limit, cutoff at 0.60 vs 0.59, unreachable storage) | Files: tests/test_knowledge.py | Done when: all knowledge tests are red, phase 1 still green

## Then code (green)

- [ ] 4 (K1, K2): `load_help_pages` + `split_pages` in `copilot/knowledge.py` | Files: copilot/knowledge.py | Done when: tasks 1's tests pass
- [ ] 5 (K3, K4, 13a): private `_upsert`/`_query` branch, `build_index`, and `get_vector_client()` returning Pinecone when `PINECONE_API_KEY` is set (add `PINECONE_HOST` to `.env.example` + `.env`); update the two P3 setup tests | Files: copilot/knowledge.py, copilot/config.py, .env.example, tests/test_setup_phase2.py | Done when: tasks 2's tests pass, updated P3 tests pass, `git status` shows no `.env`
- [ ] 6 (K5): `build_index` counting + `rebuild-index` command in `copilot/cli.py` | Files: copilot/cli.py | Done when: task 3's K5 tests pass; by hand `python -m copilot.cli rebuild-index` prints `pages: 20, chunks: N` twice with identical numbers
- [ ] 7 (K6, K7, K8): `HelpSearch` with cutoff, ≤3 results, clear error + `search` CLI command (reads `MIN_SCORE`) | Files: copilot/knowledge.py, copilot/cli.py | Done when: K6/K7/K8 tests pass and the three try-it searches behave as the spec says
- [ ] 8 (K4, 13a): confirm production path by hand with real settings: `python -m copilot.config rag` prints 768 and a working check, index reachable with the key in `.env` | Files: none (`.env` only) | Done when: the command succeeds with Wi-Fi on and `git status` is clean of `.env`, `db/`, `qdrant_data/`

## Try it by hand (no AI)

- [ ] 9 (K5, K6, K7): rebuild twice → same counts; search "How much is the delivery fee?" → delivery fee section first with source and score; search "doodh kharab tha, wapas kar sakte hain?" → a fresh-items refund page; search "Do you have a shop in Lahore?" → not found | Files: none | Done when: every result matches the spec

## Last

- [ ] 10: run `python -m pytest -q`, paste the result, set the spec status to Done | Done when: all tests are green (Phase 1 too), plan/spec/tasks match the code
