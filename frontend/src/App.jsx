import { useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

function App() {
  const [username, setUsername] = useState("");
  const [months, setMonths] = useState(12);
  const [parseLimit, setParseLimit] = useState(250);
  const [analysisGames, setAnalysisGames] = useState(50);
  const [summary, setSummary] = useState(null);
  const [importResult, setImportResult] = useState(null);
  const [parseResult, setParseResult] = useState(null);
  const [parseSummary, setParseSummary] = useState(null);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisSummary, setAnalysisSummary] = useState(null);
  const [error, setError] = useState("");
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [loadingImport, setLoadingImport] = useState(false);
  const [loadingParse, setLoadingParse] = useState(false);
  const [loadingAnalysis, setLoadingAnalysis] = useState(false);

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

  async function runParse() {
    setLoadingParse(true);
    setError("");
    setParseResult(null);

    try {
      const parseResponse = await fetch(
        `${API_BASE}/api/players/${encodeURIComponent(username.trim())}/parse?limit=${parseLimit}`,
        { method: "POST" },
      );

      if (!parseResponse.ok) {
        const payload = await parseResponse.json().catch(() => ({}));
        throw new Error(payload.detail || "Parse request failed");
      }

      const parsePayload = await parseResponse.json();
      setParseResult(parsePayload);

      const summaryResponse = await fetch(
        `${API_BASE}/api/players/${encodeURIComponent(username.trim())}/parse-summary`,
      );
      if (summaryResponse.ok) {
        setParseSummary(await summaryResponse.json());
      }
    } catch (fetchError) {
      setError(fetchError.message || "Something went wrong");
    } finally {
      setLoadingParse(false);
    }
  }

  async function runAnalysis() {
    setLoadingAnalysis(true);
    setError("");
    setAnalysisResult(null);

    try {
      const response = await fetch(
        `${API_BASE}/api/players/${encodeURIComponent(username.trim())}/analyze?limit_games=${analysisGames}`,
        { method: "POST" },
      );

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Analysis request failed");
      }

      setAnalysisResult(await response.json());

      const summaryResponse = await fetch(
        `${API_BASE}/api/players/${encodeURIComponent(username.trim())}/analysis-summary`,
      );
      if (summaryResponse.ok) {
        setAnalysisSummary(await summaryResponse.json());
      }
    } catch (fetchError) {
      setError(fetchError.message || "Something went wrong");
    } finally {
      setLoadingAnalysis(false);
    }
  }

  return (
    <main className="container">
      <section className="card">
        <h1>Chess Gap Analyzer</h1>
        <p className="subtitle">
          Enter a Chess.com username to import, parse, and run Stockfish analysis.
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
          <button type="button" onClick={runImport} disabled={loadingImport || !username.trim()}>
            {loadingImport ? "Importing..." : "Import Games"}
          </button>
        </div>

        <div className="import-controls">
          <label htmlFor="parse-limit">Games to parse</label>
          <input
            id="parse-limit"
            type="number"
            min={1}
            max={5000}
            value={parseLimit}
            onChange={(event) => setParseLimit(Number(event.target.value || 1))}
          />
          <button type="button" onClick={runParse} disabled={loadingParse || !username.trim()}>
            {loadingParse ? "Parsing..." : "Parse PGNs"}
          </button>
        </div>

        <div className="import-controls">
          <label htmlFor="analysis-games">Games to analyze</label>
          <input
            id="analysis-games"
            type="number"
            min={1}
            max={1000}
            value={analysisGames}
            onChange={(event) => setAnalysisGames(Number(event.target.value || 1))}
          />
          <button type="button" onClick={runAnalysis} disabled={loadingAnalysis || !username.trim()}>
            {loadingAnalysis ? "Analyzing..." : "Run Stockfish"}
          </button>
        </div>

        {error && <p className="error">{error}</p>}

        {summary && (
          <div className="result">
            <h2>Player Summary</h2>
            <p><strong>Username:</strong> {summary.username}</p>
            <p>
              <strong>Profile:</strong>{" "}
              <a href={summary.url} target="_blank" rel="noreferrer">{summary.url}</a>
            </p>
            <p><strong>Archives found:</strong> {summary.archive_count}</p>
            <p><strong>Latest archive:</strong> {summary.latest_archive || "N/A"}</p>
          </div>
        )}

        {importResult && (
          <div className="result">
            <h2>Import Result</h2>
            <p><strong>Import ID:</strong> {importResult.import_id}</p>
            <p><strong>Archives processed:</strong> {importResult.processed_archives} / {importResult.archive_count}</p>
            <p><strong>Games inserted:</strong> {importResult.inserted_games}</p>
            <p><strong>Games updated:</strong> {importResult.updated_games}</p>
          </div>
        )}

        {parseResult && (
          <div className="result">
            <h2>Parse Result</h2>
            <p><strong>Games parsed:</strong> {parseResult.parsed_games} / {parseResult.total_games}</p>
            <p><strong>Failed games:</strong> {parseResult.failed_games}</p>
            <p><strong>Moves extracted:</strong> {parseResult.total_moves}</p>
          </div>
        )}

        {parseSummary && (
          <div className="result">
            <h2>Parse Summary</h2>
            <p><strong>Total moves in DB:</strong> {parseSummary.total_moves}</p>
            <p><strong>Status counts:</strong> {JSON.stringify(parseSummary.parse_counts)}</p>
          </div>
        )}

        {analysisResult && (
          <div className="result">
            <h2>Analysis Result</h2>
            <p><strong>Moves analyzed:</strong> {analysisResult.analyzed_moves} / {analysisResult.total_moves}</p>
            <p><strong>Moves failed:</strong> {analysisResult.failed_moves}</p>
            <p><strong>Moves skipped:</strong> {analysisResult.skipped_moves}</p>
            <p><strong>Depth:</strong> {analysisResult.depth}</p>
          </div>
        )}

        {analysisSummary && (
          <div className="result">
            <h2>Analysis Summary</h2>
            <p><strong>Analysis status counts:</strong> {JSON.stringify(analysisSummary.analysis_counts)}</p>
            <p><strong>Move classifications:</strong> {JSON.stringify(analysisSummary.classification_counts)}</p>
            <p>
              <strong>Average CPL:</strong>{" "}
              {analysisSummary.average_centipawn_loss === null
                ? "N/A"
                : analysisSummary.average_centipawn_loss.toFixed(2)}
            </p>
          </div>
        )}
      </section>
    </main>
  );
}

export default App;