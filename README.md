# Parlay Builder AI 🏀🏈

An AI-powered sports betting parlay builder for personal use. Uses DeepSeek LLM to analyze same-game parlays (SGPs), player props, and betting correlations for NBA and NFL games.

## Features

- 📊 **Live Odds** - Fetches odds from FanDuel, DraftKings, BetMGM via The-Odds-API
- 🧠 **AI Analysis** - DeepSeek-R1 local LLM for prop analysis and SGP correlation detection
- 📈 **Player Stats** - NBA and NFL player statistics for informed betting
- 🎯 **SGP Builder** - Build same-game parlays with AI-powered probability estimates
- 📝 **Parlay Tracking** - Save and track your parlays with win/loss recording
- 💬 **AI Chat** - Ask questions about props and betting strategy

## Tech Stack

**Backend:**
- Python FastAPI with async support
- SQLite database (local caching)
- Ollama + DeepSeek-R1 (local LLM)
- Optional Groq cloud fallback

**Frontend:**
- Next.js 14 + TypeScript
- Tailwind CSS + Tremor UI
- Recharts for visualizations

**Data Sources:**
- The-Odds-API (free tier: 500 req/month)
- nba_api (free - NBA.com data)
- nfl_data_py (free - NFL statistics)

## Prerequisites

1. **Python 3.10+**
2. **Node.js 18+**
3. **Ollama** (for local LLM)

## Quick Start

### 1. Clone and Setup Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your ODDS_API_KEY from https://the-odds-api.com/
```

### 2. Setup Ollama & DeepSeek

```bash
# Install Ollama (macOS)
brew install ollama

# Start Ollama server
ollama serve

# In another terminal, pull DeepSeek model
ollama pull deepseek-r1:8b
```

> **Note:** DeepSeek-R1 8B requires ~8GB RAM. For better performance, use the 14B model if you have 16GB+ RAM.

### 3. Start Backend

```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Backend will be available at: http://localhost:8000

API docs: http://localhost:8000/docs

### 4. Setup Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

Frontend will be available at: http://localhost:3000

## Configuration

Edit `backend/.env`:

```env
# Required: Get free key from https://the-odds-api.com/
ODDS_API_KEY=your_key_here

# LLM Provider: "ollama" (local) or "groq" (cloud)
LLM_PROVIDER=ollama

# Ollama settings (local)
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=deepseek-r1:8b

# Groq settings (optional cloud fallback)
GROQ_API_KEY=your_groq_key
GROQ_MODEL=llama-3.3-70b-versatile
```

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /games` | List upcoming games |
| `POST /games/sync` | Fetch latest games from API |
| `GET /odds/game/{id}` | Get odds for a game |
| `GET /props/game/{id}` | Get player props for a game |
| `POST /parlays` | Create a new parlay |
| `GET /parlays` | List saved parlays |
| `POST /analysis/sgp` | Analyze SGP correlation |
| `POST /analysis/prop` | Analyze a player prop |
| `GET /system/health` | System health check |

## Project Structure

```
parlay builder AI/
├── backend/
│   ├── app/
│   │   ├── api/           # FastAPI endpoints
│   │   ├── database/      # SQLite models & connection
│   │   ├── llm/           # LLM providers (Ollama, Groq)
│   │   ├── services/      # Data services (Odds, NBA, NFL)
│   │   ├── config.py      # Settings
│   │   └── main.py        # FastAPI app
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── app/           # Next.js pages
│   │   ├── components/    # React components
│   │   └── lib/           # API client
│   ├── package.json
│   └── tailwind.config.js
└── README.md
```

## Usage Tips

### Saving API Calls

The free tier of The-Odds-API allows 500 requests/month. To conserve:

1. Games and odds are cached in SQLite
2. Only sync when needed (button in UI)
3. Player stats from NBA/NFL APIs are unlimited

### Using the SGP Builder

1. Select a game from the dropdown
2. Add legs: moneyline, spread, totals, or player props
3. Click "Analyze with AI" to get correlation analysis
4. Save the parlay to track results

### Switching LLM Providers

If Ollama is slow, you can switch to Groq cloud:

1. Get API key from https://console.groq.com
2. Add `GROQ_API_KEY` to `.env`
3. Change `LLM_PROVIDER=groq`
4. Restart backend

## Troubleshooting

### "LLM not available"
- Make sure Ollama is running: `ollama serve`
- Verify model is installed: `ollama list`
- Pull model if missing: `ollama pull deepseek-r1:8b`

### "Backend not reachable"
- Start backend: `cd backend && uvicorn app.main:app --reload`
- Check port 8000 is not in use

### "No games found"
- Click "Sync NBA" or "Sync NFL" to fetch games
- Make sure ODDS_API_KEY is set in .env

## Legal Disclaimer

⚠️ **For personal use and educational purposes only.**

- This tool does not guarantee winning bets
- Gambling involves financial risk
- Check local laws regarding sports betting
- This is not financial advice

## License

MIT License - see [LICENSE](LICENSE) file for details.
