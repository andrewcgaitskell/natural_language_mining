# SPEC: Scripture topic research pipeline

Status: draft v0.1. The human owns this file. The agent proposes changes in `logs/spec-proposals.md` and never edits it.

## 1. Purpose

Find and review every verse of the Bible relevant to a topic (first topic: *compassion*), with a repeatable, auditable record. The system finds candidates with deterministic tools. A human judges them. An agent administers the process (see `AGENT.md`).

## 2. Principles

1. **Search is deterministic.** Candidate finding uses scripts, not LLM judgement. Same inputs and settings give the same candidate list.
2. **Judgement is human.** Only a person decides include, exclude or unsure, and writes the reason.
3. **The record is the memory.** Every run, setting and decision is stored in files and committed. Later work starts from the record, not from scratch. Exploratory queries made in Colab are kept in the research journal on Google Drive (see `WORKFLOW.md`). They are not part of the record until they are made into a pipeline run.
4. **Everything is checkable.** Every verse ID and quoted string can be verified against the source text by script.
5. **Keep it simple.** Plain files, CSV, Markdown, Python, NumPy. No server, no database beyond SQLite if needed.

## 3. Non-goals

- No LLM-generated summaries, interpretations or theology.
- No copyrighted translations (NIV, ESV, NRSV and similar) in the repo.
- No web UI in v1.

## 4. Repository layout

```
data/                  read-only source material, written only by tools/ingest.py
  text/<translation>/<Book>/<chapter>.md   one verse per line: "<verse_id> <text>"
  lemmas/              STEPBible-derived original-language data, normalised
  indexes/             Nave topics, OpenBible cross-references
  books.csv            book codes, names, order, chapter counts
  SOURCES.md           URL, licence, retrieval date, SHA-256 for every input
topics/<slug>/definition.md   human-written definition of the topic
reviews/<slug>/decisions.csv  human decisions (human-only file)
runs/<slug>/<run_id>/         agent-produced: candidates, logs, manifest
reports/<slug>/               merged views built by script
logs/                         agent session log, machine log, spec proposals
cache/                        embeddings and other derived files (gitignored)
tools/                        the scripts
nlm/                          the shared Python library, used by tools/ and from Colab
colab/                        Colab notebooks: research workbench and pipeline runner
pyproject.toml                makes nlm installable (pip install -e .)
WORKFLOW.md                   how Claude Code, Colab, GitHub and Drive are used, and how changes are made
tests/                        tests and the gold set
```

## 5. Data model

**Verse ID**: `<BookCode>.<chapter>.<verse>`, for example `Luke.10.33`. Book codes follow OSIS and are listed in `data/books.csv`. Every translation is keyed by these IDs.

**Versification**: the base is the WEB's numbering. Other translations are mapped to it where numbering differs (Psalms superscriptions, split or merged verses). Mapping files live in `data/versification/`. A verse with no mapping is reported, not guessed.

**candidates.csv** (agent run output, one row per verse per method):
`verse_id, method, query_or_seed, score, matched_text`
- `method` is one of `keyword`, `lemma`, `embedding`, `index_nave`, `index_xref`.
- `score` is empty for methods without one.

**decisions.csv** (human only):
`verse_id, decision, reason, reviewer, date`
- `decision` is one of `include`, `exclude`, `unsure`.
- `reason` is required and non-empty.

**manifest.json** (per run): run id, timestamp, topic, hash of `definition.md`, git commit, tool versions, Python and package versions, embedding model name and checksum, the checksum of the stored embedding vectors used, the machine that ran it (platform, CPU model, number of CPUs, Python version), all settings, checksums of every input file.

## 6. Pipeline

Each stage is a script in `tools/`. Each reads files, writes files, and exits non-zero on failure.

| Stage | Script | What it does |
|---|---|---|
| 0 | `ingest.py` | Download and normalise sources into `data/`. Records URL, licence and checksum. Human-approved step. Sets files read-only afterwards. |
| 1 | `verify.py` | Checks that verse IDs exist and quoted strings occur in the named translation. Used by every other stage and by tests. |
| 2 | `search_keyword.py` | Case-insensitive, stemmed search of a word list over a translation. Word list comes from the topic's `terms.txt`. |
| 3 | `search_lemma.py` | Finds verses containing listed original-language lemmas (Hebrew and Greek) via the STEPBible-derived data. |
| 4 | `search_embed.py` | Embedding similarity (see section 7). |
| 5 | `build_candidates.py` | Merges stage 2 to 4 and index lookups into `candidates.csv`, one row per verse and method. |
| 6 | `build_review_sheet.py` | Produces `review.csv` for the human: verse, text, methods that found it, best score, neighbouring verses, blank decision columns. Verses already decided are excluded unless the run changed. |
| 7 | `diff_runs.py` | Compares two runs: new candidates, dropped candidates, score changes, and decided verses whose evidence changed. |
| 8 | `replay.py` | Re-executes a run's logged searches from its manifest and reports any difference. |
| 9 | `report.py` | Merges the latest run with `decisions.csv` into `reports/<slug>/report.md`, with a section for each decision value plus an `unreviewed` section. |
| 10 | `eval_gold.py` | Scores a run against the gold set (section 8). |
| 11 | `render.py` | Takes a list of verse IDs and a translation, and outputs the text from `data/`. Plain lookup. |

## 7. Embedding search spec

- Library: `sentence-transformers`, running locally on CPU. No API calls.
- Model: configurable. Start with `all-mpnet-base-v2` or `all-MiniLM-L6-v2` for speed and compare with `BAAI/bge-base-en-v1.5`. Follow the model card for any query prefix. Record the exact model name and a checksum in the manifest.
- Unit: a window of the verse plus one verse each side, within the same chapter. The row is keyed by the centre verse.
- Embed the whole of the chosen translation once. Store vectors as float32 `.npy` in `cache/` with a metadata file. `cache/` is not committed. Colab keeps a copy in Google Drive (`MyDrive/natural_language_mining/cache/`). The manifest records the vectors' checksum, so a replay can tell whether it is using the same vectors.
- Search: exact brute-force cosine similarity in NumPy. No approximate index.
- Ties: sort by score descending, then verse ID, so output order is stable.
- Queries: seeds listed in `topics/<slug>/seeds.md` (phrases and verse IDs). Each seed is searched separately. Output the top N per seed, with N and the score floor in the settings.
- Run on at least two translations (WEB plus one other public-domain) and report the union with the translation that found each.

## 8. Evaluation

- Gold set: verses listed under the matching topic in Nave's Topical Bible and OpenBible.info topics, stored in `tests/gold/<slug>.csv`.
- Metrics: recall and precision of each method against the gold set, at several cut-offs. Report as a table in the run folder.
- The gold set is a rough guide, not truth. The human decides what counts.

## 9. Determinism and records

- Pin dependencies in `requirements.txt` with exact versions.
- Fix the embedding model, window size, translation, word lists and thresholds in a settings file per run. Never rely on defaults.
- `replay.py` must reproduce the keyword, lemma and index layers exactly, on any machine. For the embedding layer it reports two checks: (a) searching with the stored vectors must give exactly the same results; (b) recomputing the vectors must match the stored ones, and the top-N lists must agree except for verses near the cut-off, within tolerances set at M6 from measured differences between machines and recorded here. It reports which machine made the stored vectors and which machine ran the replay.
- Any change to `definition.md` starts a new run lineage. Do not edit past runs.

## 10. Licences and attribution

- Bible texts: public domain only (WEB, KJV, ASV, YLT, Douay-Rheims).
- STEPBible data: CC BY 4.0. OpenBible.info data: CC BY. Record attribution in `data/SOURCES.md` and in every report footer.
- Check each upstream file's licence at ingest. Record anything unclear and ask the human before including it.

## 11. Milestones

Work in this order. Each ends with passing tests and a commit.

1. **M0 Skeleton.** `requirements.txt`, venv setup notes, test runner.
2. **M1 Ingest WEB.** `ingest.py` for the WEB into the chapter-file format, with checksums and `SOURCES.md`, and `data/books.csv` built from the ingested text. Tests: verse counts per book, spot checks.
3. **M2 Verify.** `verify.py` and tests, including rejecting fabricated IDs and quotes.
4. **M3 Keyword search** and `candidates.csv`.
5. **M4 Indexes.** Ingest Nave and OpenBible cross-references.
6. **M5 Lemma search.** Ingest STEPBible data, document its format in `data/SOURCES.md`, then build the lemma search.
7. **M6 Embeddings** with the spec in section 7.
8. **M7 Review sheet, diff, replay, report.**
9. **M8 Gold set evaluation.**
10. **M9 Translation rendering and versification mapping.**

## 12. Acceptance for the compassion topic

- `definition.md` and `seeds.md` written by the human.
- A run produces candidates from all methods, a review sheet, and a replay report with no differences in the deterministic layers.
- A human completes a review of the sheet, and `report.py` produces a report with every candidate accounted for.
- `eval_gold.py` runs and its table is stored with the run.
