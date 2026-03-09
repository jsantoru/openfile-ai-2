# Chess Gap Analyzer (Scaffold)

Initial full-stack scaffold for a Chess.com improvement analyzer.

## Stack
- Frontend: React + Vite
- Backend: FastAPI
- Database: Postgres
- Runtime: Docker Compose
- Engine: Stockfish (installed in backend container)

## Run
```bash
docker compose up --build
```

Then open:
- Frontend: http://localhost:5173
- Backend docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/health

## Current endpoints
- `GET /api/health`
- `GET /api/chesscom/{username}/summary`
- `POST /api/chesscom/{username}/import?months=12`
- `GET /api/imports/{import_id}`
- `GET /api/players/{username}/snapshot`
- `POST /api/players/{username}/parse?limit=250&force_reparse=false`
- `GET /api/players/{username}/parse-summary`
- `POST /api/players/{username}/analyze?limit_games=50&force_reanalyze=false&depth=15`
- `GET /api/players/{username}/analysis-summary`
- `GET /api/players/{username}/overview`
- `GET /api/players/{username}/openings?min_games=5&limit=20`
- `GET /api/players/{username}/trends?limit_games=100`
- `GET /api/players/{username}/blunders?limit=50`

## Next feature targets
- Wire new aggregate endpoints into dashboard visuals
- Background worker queue for async analysis jobs
- Add weekly/monthly trend rollups and training recommendations