# Chess Gap Analyzer - Project Plan

## 1) Product Goal
Build a web app that identifies recurring weaknesses in a Chess.com player's games and explains what is most likely holding back rating improvement.

Primary user flow:
1. Enter Chess.com username.
2. Import and analyze available game history.
3. View trend-based diagnostics and prioritized improvement actions.

## 2) Current Status (2026-03-08)
Completed:
- Docker Compose with `frontend`, `backend`, and `db` services.
- FastAPI shell with health endpoint.
- Chess.com summary endpoint for username validation and archive availability.
- React shell UI with username input and backend call wiring.

In progress:
- Running stack locally with Docker (environment-dependent).

## 3) Architecture
- Frontend: React + Vite
- Backend: FastAPI
- Database: Postgres
- Background jobs: Redis + worker queue (Celery or RQ) for game ingestion + engine analysis
- Engine: Stockfish for objective move evaluation
- Optional assistant layer: LLM for explanation text only (not scoring)

## 4) Milestones

### Milestone A: Data Ingestion Foundation
Deliverable: Persist user games from Chess.com into Postgres.

Tasks:
- Add DB schema + migrations.
- Build endpoint `POST /api/chesscom/{username}/import`.
- Fetch monthly archive list, then monthly PGN/game JSON data.
- Upsert player, game, and archive records.
- Track import job status and failures.

Exit criteria:
- Importing a username with 500+ games completes without duplicates.
- Re-import is idempotent.

### Milestone B: Game Parsing + Feature Extraction
Deliverable: Structured per-game and per-move records for analysis.

Tasks:
- Parse PGN into move list and metadata (time control, ECO, result, opening name, termination).
- Extract move timestamps where available.
- Store normalized move sequence and board state references.
- Create phase segmentation (opening/middlegame/endgame).

Exit criteria:
- 95%+ of imported games parse successfully.
- Failed parses are logged and retriable.

### Milestone C: Engine Analysis Pipeline
Deliverable: Baseline objective quality metrics.

Tasks:
- Integrate Stockfish worker service.
- Analyze user moves with fixed-depth/fixed-time settings.
- Persist best move, played move, eval before/after, centipawn loss.
- Classify inaccuracy/mistake/blunder thresholds.

Exit criteria:
- Analysis completes asynchronously without blocking API.
- At least one user with 1,000 games can be processed end-to-end.

### Milestone D: Gap Detection Metrics
Deliverable: Recurring weakness detection and trend aggregation.

Tasks:
- Opening weakness metrics by ECO and color.
- Tactical loss patterns (large eval drops by motif heuristics).
- Endgame conversion/save rates by eval bucket.
- Time-trouble blunder rates by clock bucket.
- Rolling trend windows (e.g., last 30/100 games).

Exit criteria:
- Dashboard surfaces top recurring issues by frequency and impact.
- Metrics are stable across re-analysis runs.

### Milestone E: Insights UX
Deliverable: Decision-ready frontend dashboards.

Tasks:
- Overview cards: top 5 weaknesses.
- Drill-down by color/time control/opening.
- Game list with critical moments.
- Trend charts for error rates and conversion metrics.

Exit criteria:
- User can identify 2-3 highest-priority improvement areas in under 2 minutes.

### Milestone F: Coaching Layer (Optional)
Deliverable: Actionable training recommendations.

Tasks:
- Rule-based recommendation templates tied to detected gaps.
- Optional LLM-generated plain-language summaries with strict guardrails.
- Weekly focus plan generator.

Exit criteria:
- Recommendations map directly to measurable weaknesses.

## 5) Data Model (Initial)
Core tables:
- `players` (id, chesscom_username, profile fields)
- `imports` (id, player_id, status, started_at, completed_at, error)
- `games` (id, player_id, chesscom_game_id/url, played_at, color, result, eco, opening, time_control, pgn)
- `moves` (id, game_id, move_number, san, uci, fen_before, fen_after, clock_ms)
- `engine_analysis` (id, move_id, best_uci, played_uci, eval_before_cp, eval_after_cp, cpl, classification)
- `aggregates` (id, player_id, metric_key, metric_value, computed_at)

## 6) API Roadmap
Near-term endpoints:
- `POST /api/chesscom/{username}/import`
- `GET /api/imports/{import_id}`
- `GET /api/players/{username}/overview`
- `GET /api/players/{username}/openings`
- `GET /api/players/{username}/blunders`
- `GET /api/players/{username}/trends`

## 7) Non-Functional Requirements
- Idempotent imports and safe retries.
- Job queue for long-running tasks.
- Basic observability: structured logs + job metrics.
- API response times under 300ms for aggregated endpoints.

## 8) Risks and Mitigations
- Large game histories increase analysis cost.
  - Mitigation: queue-based async processing + analysis batching.
- Chess.com API/network variability.
  - Mitigation: retry with backoff + import checkpoints.
- Engine throughput bottlenecks.
  - Mitigation: tune depth/time, parallel worker pools, prioritize recent games first.

## 9) Execution Order for Next 5 Work Sessions
1. Add schema + migration tooling + import status table.
2. Implement archive/game ingestion endpoint and idempotent upserts.
3. Parse PGNs into moves and store normalized game data.
4. Add background worker + Stockfish integration for per-move scoring.
5. Build first dashboard: top weaknesses + trend charts.

## 10) Definition of MVP Done
MVP is complete when a user can enter a Chess.com username and receive:
- Imported and analyzed game history (at least recent 6-12 months).
- Top recurring mistakes with frequency + estimated impact.
- Breakdown by color, opening, and time control.
- A short prioritized improvement plan.