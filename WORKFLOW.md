# Working with Claude Code and Colab in parallel

## The rule

**GitHub is the only place where the project lives.** Claude Code and Colab are two
workplaces that check out the repo, do work, and push it back. Nothing that matters is kept
only on a laptop, in a Colab runtime or in a chat.

| Where | What it is for | What it writes |
|---|---|---|
| **Claude Code** (on your Mac, or a cloud session at claude.ai/code) | Building the tools (milestones), tests, running the deterministic stages, review sheets, diffs, status questions | `tools/`, `tests/`, `runs/`, `reports/`, `logs/` |
| **Colab** (`colab/pipeline.ipynb`) | Stages that need the open internet or a lot of compute: `ingest.py` (downloads texts and data), `search_embed.py` (downloads the model, embeds every verse) | `data/` (ingest only), `runs/`, `reports/`, `logs/` |
| **You** (GitHub website, Colab file editor or any editor) | The human-owned files | `topics/`, `reviews/`, `SPEC.md`, `AGENT.md` |
| **Google Drive** | A cache only: embeddings, the downloaded model, pip downloads. Losing it costs time, not research. | `MyDrive/natural_language_mining/` |

Why this split: Claude Code cloud sessions only reach an allowed list of hosts, and Hugging
Face and the Bible text sources are not on it. Colab can reach them. Claude Code is where the
agent rules in `AGENT.md` and the permissions in `.claude/settings.json` are enforced, so
the agent work stays there. You don't need to install Claude Code in Colab.

## A normal cycle

1. **Build in Claude Code.** Start a session, say "Read SPEC.md and AGENT.md. Implement
   milestone M*n*, then stop." Review the work and merge it on GitHub.
2. **Run in Colab when a stage needs it.** Open `colab/pipeline.ipynb` from GitHub in Colab,
   set the commands to run, choose *Runtime → Run all*. The last cell commits and pushes
   the outputs to `main`.
3. **Review.** Open the review sheet from `runs/`, fill in `reviews/<slug>/decisions.csv`
   yourself, commit it.
4. **Back in Claude Code**, the agent starts by reading `git log`, `logs/session.log` and the
   latest manifest (`AGENT.md`, "Start of every session"), so it picks up whatever Colab
   and you did.

## Why nothing gets lost

- **Research outputs** (runs, reports, decisions, logs) are committed to GitHub at the end of
  every Colab run. If the push fails, the notebook saves a `git bundle` of your commits to
  Drive, so they can still be recovered (see "If something goes wrong").
- **Evolving documents** (`SPEC.md`, `AGENT.md`, topic definitions) change only by commits, so
  every version is in the history. The agent proposes changes in `logs/spec-proposals.md`
  and you decide.
- **Memory between sessions** is the record itself: `logs/session.log` (one line per action,
  from both Claude Code and Colab), each run's `manifest.json`, and the git log. No chat
  history is needed.
- **Running both at once is safe** because each writes to different places: Claude Code
  build work goes through branches and pull requests, Colab run output goes straight to
  `main` in new `runs/<slug>/<run_id>/` folders. The one shared file, `logs/session.log`,
  is marked in `.gitattributes` to merge by keeping both sides' lines.

## One-time Colab setup

1. **A GitHub token, so Colab can push.** On GitHub: *Settings → Developer settings →
   Fine-grained tokens → Generate new token*. Repository access: only
   `natural_language_mining`. Permissions: *Contents: Read and write*. Copy the token.
2. **Store it in Colab, not in the notebook.** In Colab, click the key icon (Secrets) in the
   left bar, add a secret named `GITHUB_TOKEN`, paste the token, and allow notebook access.
3. **Open the notebook.** *File → Open notebook → GitHub*, enter
   `andrewcgaitskell/natural_language_mining`, pick `colab/pipeline.ipynb`.

## Replay and different machines

Colab may give you a different machine each time, and Claude Code runs somewhere else again.
Keyword, lemma and index results are exact on any machine. Embedding scores can differ in the
last decimal places between machines. The notebook keeps the embedding vectors on Drive, so a
replay that reuses them is exact, and it records the machine it ran on in
`logs/machines.log`. A spec change to make this official is proposed in
`logs/spec-proposals.md`.

## If something goes wrong

- **Push failed at the end of a Colab run:** the notebook writes
  `MyDrive/natural_language_mining/unpushed-<time>.bundle`. To recover in a fresh Colab
  session after running the setup cells:
  `git pull /content/drive/MyDrive/natural_language_mining/unpushed-<time>.bundle main`,
  then run the save cell again.
- **Colab disconnected mid-run:** nothing was committed from that run. Run the notebook again.
  The embedding cache on Drive means work already done is not repeated.
- **Merge conflict on push:** the notebook stops and shows the files. Usually one of your own
  files was edited in two places. Fix it in the Colab terminal or ask Claude Code.
