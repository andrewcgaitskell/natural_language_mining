# Scripture research pipeline

Read `SPEC.md` for what this is and `AGENT.md` for the agent's rules.

## One-time setup (Mac, Apple silicon)

```bash
git clone https://github.com/andrewcgaitskell/natural_language_mining.git
cd natural_language_mining
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
```

The `.venv/` folder is in `.gitignore`, so it is never committed.

`requirements.txt` is empty until M0. The agent adds pinned dependencies, and you approve them.

## Research in Colab

You and Claude Code build the library (`nlm/`) and tools here. You do your research in Colab with `colab/research.ipynb`, which records every query to Google Drive so you can pick up where you left off. See `WORKFLOW.md`.

## Phases

- **Build phase:** `cp .claude/settings.build.json .claude/settings.json`, then start `claude` and say:
  "Read SPEC.md and AGENT.md. Implement milestone M0, then stop."
  Review and approve each step. Do one milestone per session.
- **Operate phase:** restore the operate settings (`git checkout .claude/settings.json`), then ask for runs.

Check what is active with `/permissions` inside Claude Code. Rule syntax can change between versions, so test that a denied action (for example, editing `reviews/`) really is refused.

## Your files, not the agent's

- `topics/<slug>/definition.md`, `terms.txt`, `seeds.md`
- `reviews/<slug>/decisions.csv`
- `SPEC.md`, `AGENT.md`

Edit these yourself in an editor or spreadsheet.
