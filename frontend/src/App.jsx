import { useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

function App() {
  const [username, setUsername] = useState("");
  const [months, setMonths] = useState(12);
  const [summary, setSummary] = useState(null);
  const [importResult, setImportResult] = useState(null);
  const [error, setError] = useState("");
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [loadingImport, setLoadingImport] = useState(false);

  async function fetchSummary(event) {
    event.preventDefault();
    setLoadingSummary(true);
    setError("");
    setSummary(null);

    try {
      const response = await fetch(
        `${API_BASE}/api/chesscom/${encodeURIComponent(username.trim())}/summary`,
      );

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Summary request failed");
      }

      const payload = await response.json();
      setSummary(payload);
    } catch (fetchError) {
      setError(fetchError.message || "Something went wrong");
    } finally {
      setLoadingSummary(false);
    }
  }

  async function runImport() {
    setLoadingImport(true);
    setError("");
    setImportResult(null);

    try {
      const response = await fetch(
        `${API_BASE}/api/chesscom/${encodeURIComponent(username.trim())}/import?months=${months}`,
        { method: "POST" },
      );

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Import request failed");
      }

      const payload = await response.json();
      setImportResult(payload);
    } catch (fetchError) {
      setError(fetchError.message || "Something went wrong");
    } finally {
      setLoadingImport(false);
    }
  }

  return (
    <main className="container">
      <section className="card">
        <h1>Chess Gap Analyzer</h1>
        <p className="subtitle">
          Enter a Chess.com username to import game history and begin weakness analysis.
        </p>

        <form onSubmit={fetchSummary} className="form">
          <input
            type="text"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="e.g. hikaru"
            required
          />
          <button type="submit" disabled={loadingSummary || !username.trim()}>
            {loadingSummary ? "Fetching..." : "Fetch Summary"}
          </button>
        </form>

        <div className="import-controls">
          <label htmlFor="months">Months to import</label>
          <input
            id="months"
            type="number"
            min={1}
            max={120}
            value={months}
            onChange={(event) => setMonths(Number(event.target.value || 1))}
          />
          <button
            type="button"
            onClick={runImport}
            disabled={loadingImport || !username.trim()}
          >
            {loadingImport ? "Importing..." : "Import Games"}
          </button>
        </div>

        {error && <p className="error">{error}</p>}

        {summary && (
          <div className="result">
            <h2>Player Summary</h2>
            <p>
              <strong>Username:</strong> {summary.username}
            </p>
            <p>
              <strong>Profile:</strong>{" "}
              <a href={summary.url} target="_blank" rel="noreferrer">
                {summary.url}
              </a>
            </p>
            <p>
              <strong>Archives found:</strong> {summary.archive_count}
            </p>
            <p>
              <strong>Latest archive:</strong> {summary.latest_archive || "N/A"}
            </p>
          </div>
        )}

        {importResult && (
          <div className="result">
            <h2>Import Result</h2>
            <p>
              <strong>Import ID:</strong> {importResult.import_id}
            </p>
            <p>
              <strong>Archives processed:</strong> {importResult.processed_archives} / {importResult.archive_count}
            </p>
            <p>
              <strong>Games inserted:</strong> {importResult.inserted_games}
            </p>
            <p>
              <strong>Games updated:</strong> {importResult.updated_games}
            </p>
          </div>
        )}
      </section>
    </main>
  );
}

export default App;