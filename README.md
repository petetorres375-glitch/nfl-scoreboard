# nfl-scoreboard

A live NFL scoreboard built with Flask and Socket.IO. Polls ESPN's public scoreboard API every 15 seconds and pushes updates to every connected browser in real time — no page refresh needed.

## Pages

- **`/`** — live game cards: score by quarter, possession indicator, down & distance, red zone flag, timeouts remaining, and a scrolling news ticker
- **`/standings`** — all 8 divisions (AFC/NFC × East/North/South/West)
- **`/leaders`** — per-game passing/rushing/receiving leaders

## Live alerts

The dashboard flashes and drops a ticker alert on scoring/possession-changing plays:

- 🏈 **Touchdown** — red flash, ticker alert
- 🔄 **Turnover** (interception or fumble recovery) — blue flash, ticker alert

A pick-six counts as a touchdown, not a turnover — red wins when a play is both.

## Requirements

- Python 3.11+

## Setup

```bash
git clone https://github.com/petetorres375-glitch/nfl-scoreboard.git
cd nfl-scoreboard

pip install -r requirements-dev.txt
```

## Usage

```bash
python app.py
```

Open `http://localhost:5001`.

## Tests

```bash
pytest tests/
```

## Data source

All data comes from ESPN's public (unauthenticated) site API — no API key required:

- Scoreboard: `site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard`
- Standings: `site.api.espn.com/apis/v2/sports/football/nfl/standings`
- Per-game summary (leaders): `site.api.espn.com/apis/site/v2/sports/football/nfl/summary`

This is an undocumented API with no published rate limits or guarantees — keep request volume reasonable.

## Live Demo

[https://web-production-a7325.up.railway.app/](https://web-production-a7325.up.railway.app/)

## Deploy to Railway

1. Go to [railway.app](https://railway.app) → **New Project → Deploy from GitHub repo**
2. Select this repository
3. Railway detects the `Procfile` and deploys automatically — no environment variables needed
