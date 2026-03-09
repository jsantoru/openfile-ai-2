import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";
const DEFAULT_USERNAME = "joeytw0shoes";

function StatRow({ label, value }) {
  return (
    <div className="stat-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function App() {
  const [username, setUsername] = useState(DEFAULT_USERNAME);
  const [months, setMonths] = useState(12);
  const [parseLimit, setParseLimit] = useState(250);
  const [analysisGames, setAnalysisGames] = useState(5);
  const [summary, setSummary] = useState(null);
  const [importResult, setImportResult] = useState(null);
  const [parseResult, setParseResult] = useState(null);
  const [parseSummary, setParseSummary] = useState(null);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisSummary, setAnalysisSummary] = useState(null);
  const [overview, setOverview] = useState(null);
  const [openings, setOpenings] = useState(null);
  const [trends, setTrends] = useState(null);
  const [blunders, setBlunders] = useState(null);
  const [error, setError] = useState("");
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [loadingImport, setLoadingImport] = useState(false);
  const [loadingParse, setLoadingParse] = useState(false);
  const [loadingAnalysis, setLoadingAnalysis] = useState(false);
  const [loadingMetrics, setLoadingMetrics] = useState(false);

  const hasUsername = Boolean(username.trim());

  function applySnapshot(snapshot) {
    if (!snapshot) {
      return;
    }

    setSummary(snapshot.summary || null);
    setImportResult(snapshot.import_result || null);
    setParseResult(snapshot.parse_result || null);
    setParseSummary(snapshot.parse_summary || null);
    setAnalysisResult(snapshot.analysis_result || null);
    setAnalysisSummary(snapshot.analysis_summary || null);
  }

  async function loadMilestoneDMetrics(targetUsername) {
    setLoadingMetrics(true);
    try {
      const encoded = encodeURIComponent(targetUsername.trim());
      const [overviewRes, openingsRes, trendsRes, blundersRes] = await Promise.all([
        fetch(`${API_BASE}/api/players/${encoded}/overview`),
        fetch(`${API_BASE}/api/players/${encoded}/openings?min_games=2&limit=10`),
        fetch(`${API_BASE}/api/players/${encoded}/trends?limit_games=25`),
        fetch(`${API_BASE}/api/players/${encoded}/blunders?limit=25`),
      ]);

      if (!overviewRes.ok || !openingsRes.ok || !trendsRes.ok || !blundersRes.ok) {
        throw new Error("Failed to load one or more metrics endpoints");
      }

      setOverview(await overviewRes.json());
      setOpenings(await openingsRes.json());
      setTrends(await trendsRes.json());
      setBlunders(await blundersRes.json());
    } catch (metricsError) {
      setError(metricsError.message || "Could not load metrics");
    } finally {
      setLoadingMetrics(false);
    }
  }

  useEffect(() => {
    async function preloadFromDatabase() {
      setLoadingSummary(true);
      try {
        const response = await fetch(
          `${API_BASE}/api/players/${encodeURIComponent(DEFAULT_USERNAME)}/snapshot`,
        );

        if (response.status === 404) {
          return;
        }

        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.detail || "Snapshot preload failed");
        }

        applySnapshot(await response.json());
        await loadMilestoneDMetrics(DEFAULT_USERNAME);
      } catch (preloadError) {
        setError(preloadError.message || "Could not preload user snapshot");
      } finally {
        setLoadingSummary(false);
      }
    }

    preloadFromDatabase();
  }, []);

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

      setSummary(await response.json());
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

      setImportResult(await response.json());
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

      setParseResult(await parseResponse.json());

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
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">Chess Gap</div>
        <p className="sidebar-copy">
          Diagnose recurring mistakes from your Chess.com games using PGN parsing and Stockfish analysis.
        </p>

        <div className="sidebar-group">
          <p className="sidebar-label">Workflow</p>
          <div className="step">1. Fetch profile</div>
          <div className="step">2. Import games</div>
          <div className="step">3. Parse moves</div>
          <div className="step">4. Analyze positions</div>
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <h1>Analysis Workspace</h1>
            <p>Modern chess improvement diagnostics powered by your own game history.</p>
          </div>
        </header>

        <section className="panel controls-panel">
          <form onSubmit={fetchSummary} className="username-row">
            <input
              type="text"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Enter Chess.com username"
              required
            />
            <button type="submit" disabled={loadingSummary || !hasUsername}>
              {loadingSummary ? "Loading..." : "Fetch Profile"}
            </button>
          </form>

          <div className="ops-grid">
            <div className="op-card">
              <label htmlFor="months">Import Months</label>
              <input
                id="months"
                type="number"
                min={1}
                max={120}
                value={months}
                onChange={(event) => setMonths(Number(event.target.value || 1))}
              />
              <button type="button" onClick={runImport} disabled={loadingImport || !hasUsername}>
                {loadingImport ? "Importing..." : "Run Import"}
              </button>
            </div>

            <div className="op-card">
              <label htmlFor="parse-limit">Parse Games</label>
              <input
                id="parse-limit"
                type="number"
                min={1}
                max={5000}
                value={parseLimit}
                onChange={(event) => setParseLimit(Number(event.target.value || 1))}
              />
              <button type="button" onClick={runParse} disabled={loadingParse || !hasUsername}>
                {loadingParse ? "Parsing..." : "Run Parse"}
              </button>
            </div>

            <div className="op-card">
              <label htmlFor="analysis-games">Analyze Games</label>
              <input
                id="analysis-games"
                type="number"
                min={1}
                max={1000}
                value={analysisGames}
                onChange={(event) => setAnalysisGames(Number(event.target.value || 1))}
              />
              <button
                type="button"
                onClick={runAnalysis}
                disabled={loadingAnalysis || !hasUsername}
              >
                {loadingAnalysis ? "Analyzing..." : "Run Stockfish"}
              </button>
            </div>
          </div>

          <button
            type="button"
            className="metrics-btn"
            onClick={() => loadMilestoneDMetrics(username)}
            disabled={loadingMetrics || !hasUsername}
          >
            {loadingMetrics ? "Loading Metrics..." : "Load Metrics (Milestone D)"}
          </button>

          {error && <div className="error-banner">{error}</div>}
        </section>

        <section className="results-grid">
          <article className="panel">
            <h2>Profile</h2>
            {summary ? (
              <>
                <StatRow label="Username" value={summary.username} />
                <StatRow label="Archives" value={summary.archive_count} />
                <StatRow label="Latest Archive" value={summary.latest_archive || "N/A"} />
                {summary.url && (
                  <a className="text-link" href={summary.url} target="_blank" rel="noreferrer">
                    Open Chess.com Profile
                  </a>
                )}
              </>
            ) : (
              <p className="empty">No profile loaded.</p>
            )}
          </article>

          <article className="panel">
            <h2>Import</h2>
            {importResult ? (
              <>
                <StatRow label="Import ID" value={importResult.import_id} />
                <StatRow
                  label="Archives Processed"
                  value={`${importResult.processed_archives} / ${importResult.archive_count}`}
                />
                <StatRow label="Inserted" value={importResult.inserted_games} />
                <StatRow label="Updated" value={importResult.updated_games} />
              </>
            ) : (
              <p className="empty">Run import to populate game data.</p>
            )}
          </article>

          <article className="panel">
            <h2>Parse</h2>
            {parseResult ? (
              <>
                <StatRow label="Games Parsed" value={`${parseResult.parsed_games} / ${parseResult.total_games}`} />
                <StatRow label="Failed" value={parseResult.failed_games} />
                <StatRow label="Moves Extracted" value={parseResult.total_moves} />
                {parseSummary && (
                  <StatRow label="Total Stored Moves" value={parseSummary.total_moves} />
                )}
              </>
            ) : (
              <p className="empty">Run PGN parsing to generate move records.</p>
            )}
          </article>

          <article className="panel">
            <h2>Engine Analysis</h2>
            {analysisResult ? (
              <>
                <StatRow
                  label="Moves Analyzed"
                  value={`${analysisResult.analyzed_moves} / ${analysisResult.total_moves}`}
                />
                <StatRow label="Failed" value={analysisResult.failed_moves} />
                <StatRow label="Skipped" value={analysisResult.skipped_moves} />
                <StatRow label="Depth" value={analysisResult.depth} />
                {analysisSummary && (
                  <StatRow
                    label="Avg CPL"
                    value={
                      analysisSummary.average_centipawn_loss === null
                        ? "N/A"
                        : analysisSummary.average_centipawn_loss.toFixed(2)
                    }
                  />
                )}
              </>
            ) : (
              <p className="empty">Run Stockfish analysis to score move quality.</p>
            )}
          </article>
        </section>

        <section className="results-grid">
          <article className="panel">
            <h2>Overview (Raw)</h2>
            <pre className="json-block">{overview ? JSON.stringify(overview, null, 2) : "No data loaded."}</pre>
          </article>
          <article className="panel">
            <h2>Openings (Raw)</h2>
            <pre className="json-block">{openings ? JSON.stringify(openings, null, 2) : "No data loaded."}</pre>
          </article>
          <article className="panel">
            <h2>Trends (Raw)</h2>
            <pre className="json-block">{trends ? JSON.stringify(trends, null, 2) : "No data loaded."}</pre>
          </article>
          <article className="panel">
            <h2>Blunders (Raw)</h2>
            <pre className="json-block">{blunders ? JSON.stringify(blunders, null, 2) : "No data loaded."}</pre>
          </article>
        </section>
      </main>
    </div>
  );
}

export default App;