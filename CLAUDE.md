# StructRAG (Incedo Mini Project 6)

Read `docs/PROJECT_GUIDE.md` first. It explains the whole project:
- how to run it;
- the live configuration;
- the folder map;
- how documents are added;
- the full step-by-step flow of a question, with file and line references;
- every web app page and API endpoint;
- tested sample questions for each feature;
- known limitations.

## Quick facts

- **Run:**
  - API: `venv\Scripts\uvicorn backend.api:app --port 8000`.
  - Web app: in `frontend`, run `npm run dev`, then open http://localhost:5173.
  - In Claude Code, use the preview configurations `structrag-api` and `structrag-web` from
    `..\.claude\launch.json`.
  - Wait for `GET /status` to show the embedder, reranker and llm all as `ready`.
- **Live question pipeline:** `backend/pipeline.py` `run()`. The benchmark in `backend/experiments` does not
  use it.
- **Answer model:** Gemini `gemini-3.5-flash-lite` through `LLM_PROVIDER=openai_compatible` in `.env`.
- **Tests:** `python -m pytest`. They use a separate database whose name must contain `test`.

## Rules for this project

- **Commits:**
  - Commit or push only when the user asks.
  - Never commit `.env`.
  - Use the GitHub no-reply email `145467582+sadhana-312006@users.noreply.github.com`, set through
    environment variables for that commit only. Never use or show the user's personal email.
- **Secrets:** never print, ask for or log API keys or passwords; hide them when showing settings.
- **Ask first:** before downloads and before changing security settings.
- **Explaining things:** the user prefers simple, clear wording, free tools and exact steps.
- **Cache version:** when code changes what evidence or answers are produced, increase
  `cache.PIPELINE_VERSION` so old cached answers are not served.
