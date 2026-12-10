# AI Web Scraper — Page Summarizer

Paste a web page URL, click **Summarize**, and get a one-line TL;DR plus key points written by Google Gemini (free tier).

- **Live app:** [_ deployed link](https://ai-web-scraper-nine-indol.vercel.app/)
- **Stack:** React + TypeScript (Vite) frontend · FastAPI (Python) backend · BeautifulSoup scraping · Google Gemini API

![Demo: pasting a URL, the loading state, then the AI summary](docs/demo.gif)

## How it works

```
Browser (React)  --POST /api/summarize {url}-->  FastAPI backend
                                                   1. fetch the page (httpx)
                                                   2. extract the main text (BeautifulSoup)
                                                   3. send the text to Gemini, get JSON back
Browser  <--  { title, tldr, key_points }  --------
```

- **Scraping** removes scripts, styles, navigation, headers and footers, and prefers the page's `<article>` or `<main>` content. Text is capped at 30,000 characters before it goes to the AI.
- **AI** uses Gemini's REST `generateContent` endpoint with a JSON response schema, so the summary always comes back as `{ tldr, key_points[] }`.
- **Safety:** only `http`/`https` URLs, a 15 s timeout, a 3 MB page limit, and every redirect hop is checked. Addresses on private networks (localhost, 10.x, 192.168.x, cloud metadata) are refused, so the deployed server can't be used to probe internal services.
- **Errors** (bad URL, site down, page needs JavaScript, AI rate limit) are shown in the UI in plain language.

## Project structure

```
ai-web-scraper/
├── backend/            FastAPI app
│   ├── app/
│   │   ├── main.py         API routes (/api/summarize, /api/health)
│   │   ├── scraper.py      fetching + text extraction
│   │   ├── summarizer.py   Gemini call
│   │   └── config.py       settings read from .env
│   ├── tests/          pytest suite (network is mocked)
│   └── .env.example    ← copy to backend/.env
├── frontend/           React app (Vite)
│   └── src/App.tsx
└── render.yaml         Render deploy config for the backend
```

## Run it locally

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/) (or plain `pip`, see below)
- Node.js 20+
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### 1. Set up the API key (`.env` file)

The `.env` file goes in the **`backend/` folder**:

```bash
cd backend
cp .env.example .env
```

Then open `backend/.env` and set your key:

```
GEMINI_API_KEY=your-gemini-api-key
```

`.env` is git-ignored, so the key is never committed. The frontend needs no `.env` for local development.

### 2. Start the backend (port 8000)

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Without uv:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install fastapi "uvicorn[standard]" httpx beautifulsoup4 lxml pydantic-settings
uvicorn app.main:app --reload --port 8000
```

Check it: <http://localhost:8000/api/health> returns `{"status":"ok"}`, and interactive API docs are at <http://localhost:8000/docs>.

### 3. Start the frontend (port 5173)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server forwards `/api` requests to the backend on port 8000, so no extra configuration is needed.

### Run the tests

```bash
cd backend
uv sync
uv run pytest
```

## Environment variables

| Where | Variable | Required | Default | Purpose |
|---|---|---|---|---|
| `backend/.env` | `GEMINI_API_KEY` | yes | — | Gemini API key |
| `backend/.env` | `GEMINI_MODEL` | no | `gemini-3.5-flash-lite` | Any Gemini model on your free tier (lite models are fastest and least often overloaded) |
| `backend/.env` | `ALLOWED_ORIGINS` | no | `http://localhost:5173` | Comma-separated frontend URLs allowed by CORS |
| frontend (build time) | `VITE_API_URL` | production only | empty | Deployed backend URL, e.g. `https://ai-web-scraper-api.onrender.com` |

## Deploy

**Backend → Render (free):** New → Blueprint → select this repo (it reads `render.yaml`). Set `GEMINI_API_KEY`, and set `ALLOWED_ORIGINS` to your Vercel URL. The free instance sleeps when idle, so the first request after a while can take ~30 s.

**Frontend → Vercel (free):** Import the repo, set **Root Directory** to `frontend` (Vite is detected automatically), and add the environment variable `VITE_API_URL` = your Render backend URL. Redeploy after changing it.

## API

`POST /api/summarize`

```json
{ "url": "https://example.com/article" }
```

Response:

```json
{
  "url": "https://example.com/article",
  "title": "Article title",
  "tldr": "One-sentence summary.",
  "key_points": ["…", "…"],
  "characters_scraped": 12345,
  "truncated": false
}
```

Errors return an HTTP 4xx/5xx status with `{ "detail": "human-readable message" }`.

## Limitations

Pages that render their content with JavaScript, or that sit behind logins or bot protection, may return little or no text; the app says so instead of producing a made-up summary.
