# Spec proposals

Proposed changes to human-owned files. The human decides; nothing here is in force until it is
copied into the file it names.

## 2026-12-18: Claude Code and Colab in parallel (see WORKFLOW.md)

Status: proposed

### 1. SPEC.md §9: replay across machines

Now: "`replay.py` must reproduce … the embedding layer to within a stated tolerance, on the
same machine."

Proposed:
> `replay.py` must reproduce the keyword, lemma and index layers exactly on any machine. For
> the embedding layer it reports two checks: (a) searching with the stored vectors must give
> exactly the same results; (b) recomputing the vectors must match the stored ones to a cosine
> similarity of at least 0.9999 each, and the top-N lists must be the same except for verses
> whose scores are within 0.001 of the cut-off. It reports which machine made the stored vectors
> and which machine ran the replay.

Why: Colab gives a different machine from session to session, and Claude Code runs elsewhere.
Floating-point results can differ in the last decimal places between CPUs. Check (a) keeps
exact repeatability; check (b) shows that a different machine agrees within the tolerance.

### 2. SPEC.md §5: manifest records the machine

Add to the manifest list: "the machine that ran it (platform, CPU model, number of CPUs, Python
version) and the checksum of the stored embedding vectors used."

Why: needed for check 1(b), and so a later reader knows where a run happened. The Colab notebook
already writes this to `logs/machines.log`.

### 3. SPEC.md §7: where the vectors live

Add: "`cache/` is not committed. Colab keeps a copy in Google Drive
(`MyDrive/natural_language_mining/cache/`). The manifest records the vectors' checksum, so a
replay can tell whether it is using the same vectors."

Why: vectors for a whole translation are tens of MB, too large to commit, but replay depends on
them.

### 4. AGENT.md "Start of every session": get the latest record first

Add a step 0: "Run `git pull --ff-only` so the record includes runs made in Colab and decisions
the human committed. If it fails, stop and report."

And add `"Bash(git pull --ff-only*)"` to `allow` in both `.claude/settings.json` and
`.claude/settings.build.json`.

Why: Colab pushes run results straight to `main`. Without a pull, the agent would report status
from an old copy.

### 5. AGENT.md "Logging": Colab lines

Add: "Lines marked `colab` in `logs/session.log` were written by the Colab notebook run by the
human. Treat those runs like your own when reporting status."
