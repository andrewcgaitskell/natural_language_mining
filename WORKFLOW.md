# How the work is split: Claude Code, Colab, GitHub, Drive

| Where | Who | What happens there | Kept in |
|---|---|---|---|
| **Claude Code** | You and Claude together | Build the library (`nlm/`), the pipeline tools (`tools/`) and tests | GitHub, through pull requests you merge |
| **Colab: `colab/research.ipynb`** | You | Research: run queries, explore results, write notes | Your queries and results: **Google Drive** (`MyDrive/natural_language_mining/journal/`). Your notebook: Drive, as your own copy |
| **Colab: `colab/pipeline.ipynb`** | You, occasionally | Stages that need the internet or long compute: downloading the Bible texts (`ingest.py`), embedding every verse | Outputs: GitHub. Embeddings cache: Drive |
| **GitHub** | | The code and the official record (SPEC, runs, decisions) | |

Colab always loads the library from GitHub, so as soon as you merge something Claude Code built,
your next session uses it. To try a branch before merging, put its name in the notebook's
`BRANCH` setting.

## Picking up where you left off

The research notebook keeps a **journal**: every query you run through `j.run(...)` is written to
Drive as it happens, with its settings, your reason, the time, the version of the library, and the
result. When you open the notebook again, cell 3 prints *where was I*: your last session's queries
and notes.

```python
hits = j.run(search_keyword, terms=["compassion", "mercy"], translation="WEB",
             why="first pass on compassion terms")
j.note("Next: try lemma search for rachamim")
j.history(contains="mercy")   # find an old query
j.load("q-20261218-101502-3fa1")   # get its result back without re-running
j.rerun("q-20261218-101502-3fa1")  # run it again, e.g. after the library changed
```

On Drive the journal is plain files: `journal.jsonl` (one line per query or note) and
`results/<query id>.csv` or `.json`. You can open them without Colab, and the CSVs open in
Google Sheets.

Each line is written the moment the query finishes, so a Colab disconnect loses at most the query
that was running. A line half-written by a crash is skipped, not fatal.

## Why Google Drive and not a cloud bucket

For one person working in Colab, Drive is the better choice:

- Colab mounts it as a folder, with no keys or setup.
- You can browse it, open results in Sheets, and it is backed up with the rest of your Drive.
- It costs nothing extra up to your Drive quota. Text journals and results are small.

A Google Cloud Storage bucket would be worth it later if other people need to read or write the
journal, if results grow to many gigabytes, or if programs outside Colab need to write to it.
`Journal` takes any folder, so moving later only means copying the folder and changing one path.

## Claude Code and your research

Claude Code doesn't see your Colab session. To get help with your research, point Claude at the
journal: paste a query id or a `j.history()` table, or ask it to read the journal through the
Google Drive connector, if your session has one. When a query proves worth keeping, ask Claude Code to
turn it into a library function or a pipeline run, so it becomes part of the official record on
GitHub.

## How changes are made: Issue → pull request → main

1. **Issue first.** Anything that needs a decision gets a GitHub Issue: a change to SPEC.md,
   AGENT.md or `.claude/` settings (label `spec-proposal`), a milestone (label `milestone`), or
   a bug. The Issue holds the why and the discussion. You decide in a comment.
2. **Pull request.** The work is done on a branch and opened as a pull request whose description
   says `Closes #<issue>`. The pull request holds the exact change.
3. **Merge to main.** Merging closes the Issue automatically, linking question, decision and
   change.

Small fixes (a typo, a broken link) can go straight to a pull request.

The files stay the record. Issues live on GitHub, not in the repo, so every accepted decision must
end up in a file (SPEC.md, AGENT.md, code) through the pull request that closes its Issue.

The agent in the operate phase has no network access, so it can't open Issues. It writes proposals
in `logs/spec-proposals.md` as `AGENT.md` says, and you (or Claude Code in a build session) turn
each one into an Issue and replace the entry with a link.

Useful views on GitHub: open proposals (`label:spec-proposal is:open`) and milestones
(`label:milestone`).

## One-time setup

1. **Research notebook:** in Colab, *File → Open notebook → GitHub*, enter
   `andrewcgaitskell/natural_language_mining`, open `colab/research.ipynb`, then
   *File → Save a copy in Drive*. Use that copy from then on. No token needed: the repo is public.
2. **Pipeline notebook (only when you need to push results to GitHub from Colab):** create a
   fine-grained GitHub token (*GitHub → Settings → Developer settings → Fine-grained tokens*),
   access to this repository only, *Contents: Read and write*. In Colab, click the key icon on the
   left, add a secret named `GITHUB_TOKEN`, and allow notebook access.

## Pipeline notebook details

`colab/pipeline.ipynb` runs the commands you list, logs each to `logs/session.log`, records the
machine in `logs/machines.log`, then commits and pushes to `main`. Its outputs go in new
`runs/<slug>/<run_id>/` folders, so it doesn't clash with Claude Code's pull requests, and
`.gitattributes` merges the log files by keeping both sides' lines.

Replay across machines: keyword, lemma and index results are exact anywhere. Embedding scores can
differ in the last decimal places between machines, so the vectors are kept on Drive and reused. SPEC.md §9 sets out the replay checks; the tolerances are set at milestone M6 (#22).

## If something goes wrong

- **The pipeline notebook couldn't push:** it saves your commits to
  `MyDrive/natural_language_mining/unpushed-<time>.bundle`. In a new session, after the setup
  cells, run
  `git pull /content/drive/MyDrive/natural_language_mining/unpushed-<time>.bundle main` in the
  terminal, then run the save cell again.
- **Merge conflict when pushing:** the notebook stops and lists the files. Fix them in the Colab
  terminal, or ask Claude Code.
- **"Drive is not mounted" from the journal:** run cell 2 first. Without Drive, the journal is
  written to the runtime's disk and lost when it ends.
