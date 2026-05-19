
# simple-agent

A minimal customer-support demo agent using OpenAI (or DeepSeek-compatible endpoints), Opik tracing, and a Chainlit UI.

## Files

- `agent.py` — entrypoint that calls `agent_core.main()`
- `chainlit_app.py` — Chainlit integration and UI event wiring
- `pyproject.toml` — project metadata and dependencies

## Setup

1. Copy `.env.example` to `.env` and fill in API/tracing values.
2. Install dependencies. You can use `pip` or your preferred tool:

```bash
pip install -e .
```

If you use `uv` to manage your development environment, you can run the package directly with `uv run` (see Run below).

## Environment variables

- `OPENAI_API_KEY` or `DEEPSEEK_API_KEY`
- `OPENAI_BASE_URL` or `DEEPSEEK_BASE_URL`
- `OPENAI_MODEL` or `DEEPSEEK_MODEL`
- `OPIK_API_KEY`
- `OPIK_PROJECT_NAME`

## Run

Run the CLI entrypoint (via `uv` or directly):

```bash
uv run agent
# or
python -m agent
```

Run the Chainlit app (web UI):

```bash
chainlit run chainlit_app.py
```

## Notes

- The `pyproject.toml` already lists runtime dependencies (Chainlit, OpenAI, opik, python-dotenv).
- Keep secrets in `.env` (already included in `.gitignore`).

---

Repository initialized and a `.gitignore` was added to keep local artifacts out of source control.

