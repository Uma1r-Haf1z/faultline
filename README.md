# Faultline

Finds what started a chain of failures, and tests a fix before you try it.

When a data centre slows down, dozens of readings go wrong together. Faultline models how 14 signals affect each other, from cooling and power through to customer response times, and works back to the one that moved first. You can then try a change in the simulation and see the predicted recovery.

## What it does

- **Your own data:** import a CSV of readings and get the likely cause. Signals missing from the file are estimated from the ones they depend on, and listed.
- **Root cause:** ranks signals by how much each explains the failure, on a map you can explore.
- **What if:** set a signal to a new value and see a 24-step forecast with its uncertainty.
- **Practice incidents:** six built-in scenarios, including a frozen sensor and several faults at once.
- **Safe actions:** risky fixes need approval, run step by step, and roll back if a step fails.
- **Audit trail:** every action is recorded in a log that shows if it was changed later.

## Start it

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22 or newer. Use two terminals:

```sh
cd backend
uv sync
uv run uvicorn faultline.api.app:app --port 8765
```

```sh
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Or run both with `docker compose up --build`.

[Ollama](https://ollama.com) with `llama3.2:3b` adds written explanations. It is optional.

## Importing a CSV

Choose **Import CSV** at the top of the page. The template there is a working example.

- One column per signal, using the names or labels from the template. Other columns are ignored and listed.
- One row per reading, oldest first, 20 to 2,000 rows. The analysis uses the whole file; charts show the last 45.
- An optional `timestamp` column with ISO dates.
- Short gaps repeat the last reading. A column missing more than 20% of its values is refused.

## Limits

- The 14 signals and how they connect are fixed. Faultline cannot learn a different system from your file.
- It was calibrated on simulated data, not a real data centre. Treat its answer as a lead to check.
- Readings far outside its calibrated range make it less reliable, and it may blame a symptom. The import warns you when that happens.
- Fixes run against a simulator. Nothing here controls real equipment.
- Roles are chosen in the page by default. Set `FAULTLINE_REQUIRE_AUTH_TOKENS=1` before letting others in; see [SECURITY.md](SECURITY.md).

More detail is in [ARCHITECTURE.md](ARCHITECTURE.md), [API_SPECIFICATION.md](API_SPECIFICATION.md) and [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## Tests

```sh
cd backend
uv run pytest
```

## Credits

Faultline is based on [PARALLAX](https://github.com/ZephyrusZorro/parallax) by Faris Ruknuddin and ZephyrusZorro, used with permission. The causal engine, agents, simulator and interface are their work. CSV import is new.

The original has no open-source license, so please ask its authors before reusing this code.
