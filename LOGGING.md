# Logging Implementation Guide

## Overview
Comprehensive logging has been added to both backend and frontend to improve debugging, monitoring, and troubleshooting capabilities.

## Backend Logging

### Configuration
Set the log level in your `backend/.env` file:
```bash
LOG_LEVEL=INFO  # Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
```

### Features
- **Request/Response Middleware**: Automatically logs all incoming requests and outgoing responses with timing information
- **Service-Level Logging**: Detailed logging in Ollama LLM provider and Odds API service
- **Emoji Indicators**: Visual indicators for different log types (🚀 ✅ ❌ 🤖 📅)
- **Error Tracking**: Comprehensive error logging with stack traces

### Log Examples
```
INFO: 🚀 Starting Parlay Builder API
INFO: → GET /games?sport=basketball_nba
INFO: 📅 Fetching events for basketball_nba
INFO: ✅ Fetched 15 events for basketball_nba (Quota: 450 remaining)
INFO: ✅ GET /games - 200 OK (245ms)
INFO: 🤖 Generating response with Ollama (deepseek-r1:14b)
INFO: ✅ Ollama response received in 3421ms (892 tokens)
```

### Key Files
- **app/main.py**: Request/response middleware, application lifecycle logging
- **app/config.py**: Log level configuration
- **app/llm/ollama_provider.py**: LLM generation logging with timing and token counts
- **app/services/odds_api.py**: API quota tracking and event fetching logs

## Frontend Logging

### Configuration
Set the log level in your `frontend/.env` file:
```bash
NEXT_PUBLIC_LOG_LEVEL=INFO  # Options: DEBUG, INFO, WARN, ERROR
```

### Features
- **Colored Console Output**: Color-coded logs for easy visual parsing
- **API Request Tracking**: Automatic logging of all API requests/responses via axios interceptors
- **Specialized Methods**: 
  - `logger.api()` - API call logging with status codes and timing
  - `logger.llm()` - LLM response logging with model and token info
  - `logger.group()` - Grouped console logs for complex operations
  - `logger.time()` - Performance timing measurements
- **Log Levels**: DEBUG (🔍), INFO (📘), SUCCESS (✅), WARN (⚠️), ERROR (❌)

### Log Examples
Browser console output:
```
🔍 [DEBUG] → GET /games {"sport":"basketball_nba","upcoming_only":true}
🌐 [API] GET /games - 200 OK (245ms)
📘 [INFO] 🎯 Starting SGP analysis {"game":"Lakers @ Warriors","legs":3,"totalOdds":250}
🤖 [LLM] deepseek-r1:14b completed in 3421ms (892 tokens)
✅ [SUCCESS] SGP analysis complete {"probability":0.42,"recommendation":"Consider"}
```

### Key Files
- **src/lib/logger.ts**: Logger class with all logging methods
- **src/lib/api.ts**: Axios interceptors for automatic API logging
- **src/components/SystemStatus.tsx**: Health check logging
- **src/app/sgp/page.tsx**: SGP analysis and parlay save logging

### Usage Example
```typescript
import { logger } from '@/lib/logger';

// Basic logging
logger.info('User action performed', { userId: 123 });
logger.error('Failed to fetch data', error);

// API logging (automatic via interceptors)
await api.get('/games'); // Automatically logged

// LLM logging
logger.llm('deepseek-r1:14b', 3421, 892);

// Grouped logs
logger.group('Complex Operation');
logger.info('Step 1 complete');
logger.info('Step 2 complete');
logger.groupEnd();

// Performance timing
logger.time('data-fetch');
await fetchData();
logger.timeEnd('data-fetch');
```

## Logging Best Practices

### When to Log
1. **Application Lifecycle**: Startup, shutdown, configuration changes
2. **API Calls**: All external API requests/responses
3. **AI/LLM Interactions**: Model requests, responses, timing, token usage
4. **User Actions**: Important user interactions (analysis requests, parlay creation)
5. **Errors**: All errors with context and stack traces
6. **Performance**: Slow operations, quota usage, timing information

### What to Log
- **Context**: Include relevant data (user ID, game ID, bet type, etc.)
- **Timing**: Duration for operations that might be slow
- **Status**: Success/failure indicators
- **Quota**: API usage and remaining quota
- **Errors**: Full error messages with stack traces in DEBUG mode

### What NOT to Log
- Sensitive data (API keys, passwords, tokens)
- Large payloads (summarize instead)
- Personal information (unless anonymized)
- Excessive debug info in production

## Log Level Recommendations

### Development
```bash
# Backend
LOG_LEVEL=DEBUG

# Frontend
NEXT_PUBLIC_LOG_LEVEL=DEBUG
```
Use DEBUG to see all operations, including request/response bodies, detailed timing, and internal state.

### Production
```bash
# Backend
LOG_LEVEL=INFO

# Frontend
NEXT_PUBLIC_LOG_LEVEL=WARN
```
Use INFO/WARN to reduce console noise while capturing important events and errors.

## Troubleshooting

### Backend logs not showing
1. Check `LOG_LEVEL` in `backend/.env`
2. Ensure you're running backend with `uvicorn app.main:app --reload` from the `backend/` directory
3. Check terminal output where uvicorn is running

### Frontend logs not showing
1. Check `NEXT_PUBLIC_LOG_LEVEL` in `frontend/.env` (or `frontend/.env.local`)
2. Open browser DevTools Console (F12 or Cmd+Option+I)
3. Ensure log level is DEBUG or INFO for development
4. Note: NEXT_PUBLIC_ prefix is required for environment variables to be available in browser

### Log output is too verbose
- Increase log level: DEBUG → INFO → WARN → ERROR
- Frontend: Only ERROR and WARN levels in production
- Backend: INFO level recommended for production

### Log output is missing context
- Lower log level to DEBUG temporarily
- Check if specific services (Ollama, Odds API) are being called
- Review axios interceptors in `frontend/src/lib/api.ts`

## Performance Impact

- **Backend**: Minimal overhead (~1-5ms per request) using Python's built-in logging
- **Frontend**: Negligible overhead; logs are synchronous console operations
- **Production**: Use WARN/ERROR levels to minimize performance impact
- **Browser**: Excessive DEBUG logging can slow down DevTools; use INFO or higher in production

## Future Enhancements

Potential improvements for consideration:
- [ ] Structured JSON logging for backend (easier parsing/monitoring)
- [ ] Log aggregation service integration (e.g., Sentry, LogRocket)
- [ ] Request correlation IDs to track requests across frontend/backend
- [ ] Performance metrics dashboard
- [ ] Log rotation and archival for backend logs
- [ ] User action analytics based on logs
