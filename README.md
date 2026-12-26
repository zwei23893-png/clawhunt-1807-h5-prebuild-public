# ClawHunt #1807 Prebuild — Candidate-Side H5 / Mini Program

> **Prebuild snapshot (vertical slice), not the final delivery.** This repository is a working prebuild for ClawHunt task **#1807** (Candidate-side H5 / Mini Program), shared for evaluation. All data is synthetic; no real personal data, no real LLM calls.

## What is included

- **`frontend/`** — React 19 + TypeScript + Vite 6 H5
  - AI identity banner on every screen: 「本服务由 AI 提供 · 可随时转人工」
  - Consent gate: start button disabled until checked; decline calls `POST /api/v1/consent` with `accepted=false` and offers a `tel:` exit; consent version (`v1`) and timestamp are sent when accepted
  - Chat / 7 registration fields: bubbles, quick replies, progress bar, voice input (Web Speech API with text fallback), handoff, policy answer card with source + disclaimer
  - Stations / slots → booking → result page: cancel, rebook (old booking replaced), navigation link, station virtual phone `tel:` link
  - Self-service personal information: view/edit (backend-synced), download copy, revoke consent & delete (backend revoke then clear local cache/session), contact human
  - `source_channel` passed from URL to the session; `localStorage` session/progress recovery; offline notice
  - Mobile layout tested at 375 / 390 / 414 px and 150% root font, with no horizontal overflow; 150% screenshots cover all five screens at all three widths
- **`mock/`** — Python 3.12 + FastAPI mock per Shared Interface Contract v1
  - Endpoints: `/api/v1/health`, `/api/v1/agent/sessions`, `/api/v1/consent`, `/api/v1/agent/sessions/{id}/messages`, `/api/v1/stations`, `/api/v1/bookings`, `/api/v1/bookings/{id}`, `/api/v1/bookings/{id}/cancel`, `/api/v1/candidates/me`, `/api/v1/rights/revoke`, `/api/v1/vault/tokenize`, `/api/v1/vault/detokenize`, `/api/v1/handoff`
  - Top-level error body `{code, message}`; masked vault values (e.g. `138****0000`, `王**`); server-side consent + 7-field validation for bookings/updates; auto-cancels the previous active booking on rebook
  - `mock/fallback_server.py` is a dependency-free stdlib fallback for environments without FastAPI
- **`docker-compose.yml`** — starts `mock` (FastAPI on `:8000`) and `frontend` (Vite on `:5173`)
- **`tests/`** — contract tests (`api_contract_test.py`), Playwright E2E (`e2e.py`), single entry (`run_all.py`)
- **`docs/openapi.json`** — static OpenAPI snapshot (13 paths / 23 schemas)

## Quick start

### Docker Compose (recommended)

```powershell
docker compose up -d --build
# frontend: http://127.0.0.1:5173/?source_channel=poster
# mock:     http://127.0.0.1:8000/api/v1/health
```

### Local (no Docker)

```powershell
# 1) mock (stdlib fallback; with FastAPI installed use `uvicorn app:app --host 127.0.0.1 --port 8000`)
cd mock
python fallback_server.py

# 2) frontend (new terminal)
cd frontend
npm install
npm run dev
# http://127.0.0.1:5173/?source_channel=poster
```

The frontend defaults to `http://127.0.0.1:8000`; override with `VITE_API_BASE` if needed.

## Tests

Prerequisites: Python 3.12+, `playwright` (`pip install playwright` and `playwright install chromium`), and both services running (`mock` on `:8000`, `frontend` on `:5173`).

```powershell
python tests\run_all.py
```

Or run separately:

```powershell
python tests\api_contract_test.py
$env:E2E_BASE_URL = "http://127.0.0.1:5173"
python tests\e2e.py
```

Optional demo recordings (WebM + MP4 when `ffmpeg` is installed; writes to `tests/recordings/`):

```powershell
python tests\record_demo.py
```

## Verification snapshot (2026-12-27)

- `npm run build` passes (TypeScript + Vite, exit 0).
- Docker Compose tested (Docker Desktop 4.103.0 / Engine 29.10.2 / Compose v5.8.1):
  - both services `Up`; `/api/v1/health` → 200; `/` → 200.
  - contract tests: **19/19 PASS**, exit 0.
  - Playwright E2E: **29 PASS**, exit 0.
  - `python tests\run_all.py`: **48 PASS**, exit 0.
- OpenAPI: **13 paths / 23 schemas**; no empty 200 response schema, no default 422 `detail` schema.
- Screenshots (18) in `tests/screenshots/`:
  - normal font: `consent-{375,390,414}.png`
  - 150% font: `{consent,chat,stations,result,self}-150pct-{375,390,414}.png` (all five screens × all three widths)
- Demo recordings in `tests/recordings/`:
  - `1807-main-flow.{mp4,webm}` — consent → 7 fields → policy card → station → booking → result → self-service → revoke
  - `1807-offline-10s.{mp4,webm}` — 10-second offline, reload restores 1/7 from local storage, continues to 2/7
- E2E covers: AI banner on every screen; consent gate/decline/version+timestamp request; 7-field completion; booking disabled before 7/7; policy card with source; station → booking → result; self-service edit/download/handoff; revoke clears local cache and backend session; 10-second offline recovery and continued registration (2/7); 150% font on consent/chat/stations/result/self at all of 375/390/414; normal-font width checks at 375/390/414.

## Scope and known limitations

This is a **prebuild**, not the final 72-hour delivery. Items to complete after award:

- Real integration with Task 1/3/5 services (current Task 1/3/5 interfaces are mocks per Shared Interface Contract v1)
- Taro-based mini-program bonus
- Custom Dockerfiles (current Compose uses official base images and installs dependencies at startup)
- Formal delivery/verification record document and final packaging

Data is synthetic (stations, policies, example names/phone values). No real personal information is used. No real LLM/LLM API is called by the mock.

## License notes

- Frontend dependencies: MIT 68 / Apache-2.0 1 / BSD-3-Clause 1 / ISC 1 (`picocolors`, dev). No CC-BY-4.0, no GPL/AGPL/LGPL/SSPL.
- Python runtime dependencies (FastAPI/Pydantic) include `typing_extensions` under PSF-2.0.
- If the buyer applies the allowed-license list strictly to every runtime/build-time transitive dependency, PSF-2.0 and ISC can be replaced/removed or confirmed in writing before final delivery.
