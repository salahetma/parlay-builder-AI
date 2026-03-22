# Comprehensive Debugging Plan

## ✅ Issues Fixed

### 1. TypeScript Errors in SGP Page (FIXED)
**File:** `frontend/src/app/sgp/page.tsx`
- Removed `console.log()` statements from JSX (lines 443, 559)
- These returned `void` which is not a valid ReactNode

### 2. Invalid Consensus Model (FIXED)
**File:** `backend/app/config.py`
- Replaced `llama-guard-3-8b` (moderation model) with `gemma-7b-it`
- All 10 models are now valid generative models

### 3. Enhanced Error Handling in Consensus Service (FIXED)
**File:** `backend/app/services/consensus_service.py`
- Added detailed logging for success metrics
- Added warning when models succeeded < threshold
- Added `warning` field to metadata response

---

## 🔍 Remaining Debug Items

### Frontend Issues

#### 1. TypeScript Error: console.log in JSX (Lines 443, 444)
**File:** `frontend/src/app/sgp/page.tsx`
**Error:** `Type 'void' is not assignable to type 'ReactNode'`
**Cause:** Using `console.log()` directly in JSX returns `void`, which is not valid JSX
**Fix:** Move `console.log` outside JSX or remove it for production

```tsx
// BEFORE (line 443):
{console.log('🔍 SGP Suggestions state:', sgpSuggestions, 'Length:', sgpSuggestions.length)}

// AFTER:
// Remove or use useEffect for logging
```

#### 2. Console.log Statements Left in Production Code
**Files:** `frontend/src/app/sgp/page.tsx` (multiple locations)
**Issue:** Debug statements like `console.log('📊 Setting SGP suggestions:...')` should be removed or wrapped in development-only checks

---

### Backend Issues

#### 3. API Endpoint Routes Missing `/api` Prefix
**Issue:** Frontend calls `/api/games/nba` but backend router is registered without `/api` prefix
**Files:** 
- `backend/app/main.py` - routers registered at root level
- `frontend/src/lib/api.ts` - baseURL is `http://localhost:8000`

**Analysis:**
- Backend: `app.include_router(games_router)` → `/games/`
- Frontend: `api.get<Game[]>('/games', ...)` → Works ✅
- Test showed: `http://localhost:8000/games/` returns data correctly

**Status:** ✅ Routes appear correct (games endpoint works)

#### 4. Consensus Models List Contains Invalid Model
**File:** `backend/app/config.py`
**Issue:** `llama-guard-3-8b` is a safety/moderation model, not suitable for SGP generation
**Impact:** May return errors or non-SGP responses during consensus
**Fix:** Replace with a valid generative model

```python
# Current:
"llama-guard-3-8b",  # This is a moderation model!

# Should be:
"gemma-7b-it",  # Or another generative model
```

#### 5. Consensus Threshold Too High for Available Models
**File:** `backend/app/config.py`
**Config:** 10 models, threshold = 6
**Risk:** If models timeout or fail, may get 0 consensus SGPs
**Suggestion:** Add fallback logic or lower threshold to 5

---

### API Contract Issues

#### 6. Frontend/Backend Parameter Alignment
**Status:** ✅ Verified - API contracts match

| Endpoint | Frontend Param | Backend Param | Status |
|----------|----------------|---------------|--------|
| `/analysis/generate-sgp` | `game_id` | `game_id` | ✅ Match |
| `/analysis/generate-sgp` | `use_consensus` | `use_consensus` | ✅ Match |
| `/games` | `sport` | `sport` | ✅ Match |

---

### Consensus Service Issues

#### 7. Fuzzy Matching May Be Too Aggressive
**File:** `backend/app/services/consensus_service.py`
**Function:** `to_fuzzy_key()`
**Issue:** Excludes line from comparison, so "Player Points Over 20.5" matches "Player Points Over 30.5"
**Risk:** May combine legs with very different risk profiles
**Suggestion:** Add line proximity check (e.g., within 2-3 points)

#### 8. Missing Error Handling in Consensus Service
**File:** `backend/app/services/consensus_service.py`
**Issue:** No handling for case where ALL models fail/timeout
**Current behavior:** Returns empty list with no user feedback
**Fix:** Add explicit error state in metadata

---

## 🔧 Fixes to Apply

### High Priority

1. **Remove console.log from JSX** (TypeScript error)
2. **Replace llama-guard-3-8b** with valid generative model
3. **Add fallback for consensus mode** when no consensus found

### Medium Priority

4. **Add line proximity check** to fuzzy matching
5. **Improve error messages** when consensus fails
6. **Add request/response logging** for debugging API calls

### Low Priority

7. **Clean up debug console.log statements** in frontend
8. **Add unit tests** for consensus service

---

## 🧪 Testing Commands

### Backend Health Check
```bash
cd backend
python3 -m uvicorn app.main:app --reload --port 8000
```

### Test API Endpoints
```bash
# Health check
curl http://localhost:8000/

# Get games
curl http://localhost:8000/games/

# Generate SGP (fast mode)
curl -X POST http://localhost:8000/analysis/generate-sgp \
  -H "Content-Type: application/json" \
  -d '{"game_id": "GAME_ID_HERE", "use_consensus": false}'

# Generate SGP (consensus mode)
curl -X POST http://localhost:8000/analysis/generate-sgp \
  -H "Content-Type: application/json" \
  -d '{"game_id": "GAME_ID_HERE", "use_consensus": true}'
```

### Frontend Type Check
```bash
cd frontend
npx tsc --noEmit
```

### Run Frontend
```bash
cd frontend
npm run dev
```

---

## 📊 Debug Logging Points

### Backend Logging (already implemented)
- `🚀 Starting Parlay Builder AI...` - Startup
- `🎰 Generating SGP for game {game_id}` - SGP request
- `🐢 Consensus mode: Querying {n} models` - Consensus start
- `✓ Model {name} responded successfully` - Model success
- `✗ Model {name} timed out` - Model failure
- `✨ Found {n} consensus SGPs` - Consensus result

### Frontend Logging (via logger.ts)
- `🤖 Auto-generating SGP suggestions` - Start generation
- `✅ Fast mode: Generated {n} SGP suggestions` - Fast mode complete
- `✅ Consensus mode: {n} SGPs` - Consensus mode complete

---

## 🚦 Recommended Fix Order

1. Fix TypeScript errors (blocks build)
2. Replace invalid consensus model
3. Test SGP generation end-to-end
4. Add error handling for edge cases
5. Clean up debug statements
