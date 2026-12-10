import { useState, type FormEvent } from 'react'

type Summary = {
  url: string
  title: string
  tldr: string
  key_points: string[]
  characters_scraped: number
  truncated: boolean
}

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

async function requestSummary(url: string): Promise<Summary> {
  let resp: Response
  try {
    resp = await fetch(`${API_URL}/api/summarize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    })
  } catch {
    throw new Error("Couldn't reach the server. Is the backend running?")
  }
  const data = await resp.json().catch(() => null)
  if (!resp.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === 'string' ? detail : `Request failed (HTTP ${resp.status}).`)
  }
  return data as Summary
}

function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

export default function App() {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<Summary | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!url.trim() || loading) return
    setLoading(true)
    setError(null)
    setSummary(null)
    try {
      setSummary(await requestSummary(url.trim()))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="page">
      <header className="intro">
        <h1>Page Summarizer</h1>
        <p>Paste a link to an article or web page and get the gist in a few seconds.</p>
      </header>

      <form className="search" onSubmit={onSubmit}>
        <label htmlFor="url" className="visually-hidden">Web page URL</label>
        <input
          id="url"
          type="text"
          inputMode="url"
          autoComplete="url"
          placeholder="https://example.com/article"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          disabled={loading}
          autoFocus
        />
        <button type="submit" disabled={loading || !url.trim()}>
          {loading ? 'Summarizing…' : 'Summarize'}
        </button>
      </form>

      <section className="result" aria-live="polite">
        {loading && (
          <div className="card loading">
            <span className="spinner" aria-hidden="true" />
            <span>Loading… reading the page and asking the AI for a summary.</span>
          </div>
        )}

        {error && (
          <div className="card error" role="alert">
            <strong>Couldn't summarize that page.</strong>
            <p>{error}</p>
          </div>
        )}

        {summary && (
          <article className="card summary">
            <a className="source" href={summary.url} target="_blank" rel="noreferrer">
              {hostOf(summary.url)} ↗
            </a>
            <h2>{summary.title || hostOf(summary.url)}</h2>
            <p className="tldr">{summary.tldr}</p>
            {summary.key_points.length > 0 && (
              <>
                <h3>Key points</h3>
                <ul>
                  {summary.key_points.map((point, i) => (
                    <li key={i}>{point}</li>
                  ))}
                </ul>
              </>
            )}
            <p className="meta">
              Summarized from {summary.characters_scraped.toLocaleString()} characters of page text
              {summary.truncated && ' (long page: only the first part was used)'}.
            </p>
          </article>
        )}
      </section>
    </main>
  )
}
