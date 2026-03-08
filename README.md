# Chess Gap Analyzer (Scaffold)

Initial full-stack scaffold for a Chess.com improvement analyzer.

## Stack
- Frontend: React + Vite
- Backend: FastAPI
- Database: Postgres
- Runtime: Docker Compose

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
- `POST /api/players/{username}/parse?limit=250&force_reparse=false`
- `GET /api/players/{username}/parse-summary`

## Next feature targets
- Integrate Stockfish worker pipeline
- Compute aggregate weakness/trend metrics
- Build first diagnostic dashboard pages