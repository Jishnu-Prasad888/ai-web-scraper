from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import get_settings
from .scraper import ScrapeError, scrape
from .summarizer import SummaryError, summarize

settings = get_settings()
app = FastAPI(title="AI Web Scraper")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class SummarizeRequest(BaseModel):
    url: str = Field(..., max_length=2048)


class SummarizeResponse(BaseModel):
    url: str
    title: str
    tldr: str
    key_points: list[str]
    characters_scraped: int
    truncated: bool


@app.exception_handler(ScrapeError)
@app.exception_handler(SummaryError)
async def handle_known_error(_, exc: ScrapeError | SummaryError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/summarize", response_model=SummarizeResponse)
async def summarize_url(req: SummarizeRequest):
    page = await scrape(req.url, settings.fetch_timeout_seconds, settings.max_page_bytes, settings.max_text_chars)
    summary = await summarize(page.text, page.title, settings.gemini_api_key, settings.gemini_model)
    return SummarizeResponse(
        url=page.url,
        title=page.title,
        tldr=summary["tldr"],
        key_points=summary["key_points"],
        characters_scraped=len(page.text),
        truncated=page.truncated,
    )
