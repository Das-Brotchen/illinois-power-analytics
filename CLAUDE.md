# CyberGIS Dashboard

A personal project: a web app for displaying geospatial data on a map, focused on Illinois power plants, their emissions and related environmental data. The goal is to practice full-stack skills (API, database, map frontend) toward a Geodata/GIS software engineer direction. The longer-term aim is an environmental/ecological dashboard.

Read `PLAN.md` at the start of every session.

## Platform and stack

- Web app: FastAPI backend (`app/`), PostgreSQL + PostGIS through SQLAlchemy and GeoAlchemy2, plain HTML/JS frontend (`static/`) with Leaflet.
- scikit-learn predicts missing capacity factors; Google Earth Engine (optional, `GEE_PROJECT_ID`) estimates tree cover.
- Dependencies are managed with `uv`. Settings live in `.env` (see `.env.example`).

## Running and testing

```bash
uv sync                                        # install
./scripts/start-db.sh                          # start the local database
uv run python -m scripts.bootstrap_database    # create and seed a new database
uv run uvicorn app.main:app --reload           # run at http://localhost:8000
./scripts/dev.sh                               # or: database and server together
uv run pytest                                  # test
uv run ruff format . && uv run ruff check .    # format and lint
```

- In the Coder dev environment, everything outside the home directory resets between sessions. Database data lives in `~/pgdata`; `scripts/start-db.sh` reinstalls PostgreSQL if needed.
- Docker does not work in that sandbox. The Docker files are for other machines; see `DEPLOYMENT.md`.
- There is no JavaScript test setup, so check frontend changes in a browser.

## Collaboration style

**Explained** (changed from Guided on 2026-10-28): Claude writes the code and explains what it is doing and why as it goes. I would rather see more features built and understand them than write every piece myself.

## Teaching approach

I want to learn while building instead of treating Claude like a black box. When introducing a new concept, fixing a tricky bug, or choosing a particular implementation, pause and walk me through what changed and why, especially where it ties to bigger CS topics such as performance or how the parts of an app talk to each other. Ask me to guess before explaining, or ask a short follow-up question afterwards to check that I understood. Coming back to it a few days later also helps.

## Standing corrections

- Do not take "it's done" or "it's checked" at face value, from Claude or anyone else, until I have looked myself. I will check what you say, and if it is not true I will ask you to change it immediately.
- When filtering markers in a cluster group, call `clusterGroup.refreshClusters()` after adding or removing markers, to prevent empty cluster badges persisting as ghost icons.

These two apply if I switch back to Guided:

- Guided means I write the implementation code. Explain what is needed, then coach and review, even for small pieces.
- "I don't know this language" is not permission to take over a feature. Break it into a piece small enough for me to write with a scaffold and explanation. Write it outright only if I say I am too tired or done, and say plainly that this is why.

## Working together

- Before building a feature, agree on how we will know it works: what I will do in the app and what I expect to see.
- After building it, check what you can, then name one specific thing for me to try. It is not done, in `PLAN.md` or a commit message, until I have tried it or say to skip that.
- When I report a cause, first ask what I did, what I expected and what happened.
- When you make a choice I did not ask for, say so, so I can overrule it.
- One feature at a time, working end to end before the next.

## Keeping PLAN.md

Claude keeps `PLAN.md` current: the app, what is done, what is next, decisions with their reasons, and problems that took real effort. Keep entries short and dated. Do not invent progress or reasons; ask if unclear.

## Code conventions

- Format and lint with Ruff. Treat warnings as bugs; suppress one only for a real false positive, with a comment saying why.
- Use descriptive names, remove dead code, and extract a helper when the same five or more lines repeat.
- Test user-facing behavior, and add a regression test when fixing a bug.
- Scripts that change data need an `if __name__ == "__main__":` guard.

## Usability

Judge each screen as a first-time user would. Handle loading, empty, populated and error states, give visible feedback for every action, and check phone widths.

## Security

No secrets in source code; keep them in `.env` or platform configuration. Validate user input, use HTTPS for network requests, and do not log sensitive data.

## Git

- Small, logical commits with messages that explain why. Build and test first.
- Commit when something works and I have tried it, then push. At the end of a session, update `PLAN.md`, commit and push, noting anything unfinished.
- Never force-push, rewrite history, delete branches, or commit secrets or build output.
- This workspace sets `GIT_AUTHOR_*` and `GIT_COMMITTER_*` environment variables that override `git config`. On every commit, override all four:
  ```bash
  GIT_AUTHOR_NAME="Gene-Yo Chang" GIT_COMMITTER_NAME="Gene-Yo Chang" \
  GIT_AUTHOR_EMAIL="204637273+Das-Brotchen@users.noreply.github.com" \
  GIT_COMMITTER_EMAIL="204637273+Das-Brotchen@users.noreply.github.com" \
  git commit
  ```
