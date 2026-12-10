"""Summarize text with the Google Gemini API (free tier) over its REST endpoint."""

import json

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM_PROMPT = (
    "You summarize web pages for a busy reader. Use only the page text you are given. "
    "Write a one-sentence TL;DR and 3 to 5 short key points. Plain text, no markdown."
)

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tldr": {"type": "STRING"},
        "key_points": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["tldr", "key_points"],
}


class SummaryError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


async def summarize(text: str, title: str, api_key: str, model: str) -> dict:
    if not api_key:
        raise SummaryError("The server has no GEMINI_API_KEY configured.", 500)

    body = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": f"Page title: {title or 'unknown'}\n\nPage text:\n{text}"}]}],
        "generationConfig": {
            "temperature": 0.3,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            resp = await client.post(
                GEMINI_URL.format(model=model),
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=body,
            )
    except httpx.TimeoutException:
        raise SummaryError("The AI service took too long to answer. Try again.", 504)
    except httpx.HTTPError:
        raise SummaryError("Couldn't reach the AI service. Try again.")

    if resp.status_code == 429:
        raise SummaryError("The AI service's free-tier rate limit was hit. Wait a minute and try again.", 429)
    if resp.status_code in (400, 401, 403) and "API key" in resp.text:
        raise SummaryError("The server's Gemini API key was rejected.", 500)
    if resp.status_code == 503:
        raise SummaryError("The AI model is busy right now (high demand). Try again in a moment.", 503)
    if resp.status_code >= 400:
        raise SummaryError(f"The AI service returned an error (HTTP {resp.status_code}).")

    try:
        candidate = resp.json()["candidates"][0]
        raw = "".join(p.get("text", "") for p in candidate["content"]["parts"])
        data = json.loads(raw)
        points = [str(p).strip() for p in data.get("key_points", []) if str(p).strip()]
        return {"tldr": str(data["tldr"]).strip(), "key_points": points}
    except (KeyError, IndexError, ValueError, TypeError):
        raise SummaryError("The AI service returned a response we couldn't read. Try again.")
