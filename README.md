# Voice Agent MVP

Cloud-deployed English voice demo. A user asks by voice, e.g. **"Give me sales for August 22, 2026"** → `STT` → LLM + `get_daily_sales_report` → `core-api` → short spoken answer.

## Architecture

```mermaid
flowchart LR
  subgraph Client["Browser"]
    U["User speaks English"]
    B["Start / Stop\nmicrophone + speakers"]
  end

  subgraph AI["ai-api (FastAPI)"]
    WSS["WSS /ws\nPCM16 16 kHz mono"]
    VAD["VAD\nwebrtcvad"]
    STT["STT\nfaster-whisper\nWHISPER_LANGUAGE=en"]
    LLM["VoiceLLM\nOpenAI-compatible + tool calling"]
    TOOLS["Read-only tools\nget_current_time\nget_daily_sales_report"]
    TTS["Piper TTS\nEnglish voice"]
  end

  subgraph Core["core-api (Spring Boot)"]
    CORE["GET /api/reports/sales/daily?date=YYYY-MM-DD\nread-only sales API"]
    DB["PostgreSQL sales\nFlyway migrations"]
  end

  subgraph Cloud["Cloud"]
    GROQ["Groq\nLLM_BASE_URL\nLLM_MODEL=openai/gpt-oss-20b\nLLM_API_KEY"]
    PAAS["HTTPS + WSS\nPORT"]
  end

  U --> B
  B -->|"WSS binary audio"| WSS
  WSS --> VAD --> STT --> LLM
  LLM <-->|"fixed tool schema"| TOOLS
  TOOLS -->|"daily report request"| CORE
  CORE --> DB
  LLM <-->|"server-side provider key"| GROQ
  LLM --> TTS
  TTS -->|"JSON transcript + WAV"| B
  B --> U
  PAAS -.-> AI
  PAAS -.-> Core
```

## Components

### `core-api`
Java 21 + Spring Boot + PostgreSQL sales API.

- `GET /health`
- `GET /api/reports/sales/daily?date=YYYY-MM-DD`
- `GET /api/reports/sales/items?productType=...`
- `GET /api/reports/sales/by-product-type`
- `GET /api/reports/sales/by-seller?from=YYYY-MM-DD&to=YYYY-MM-DD&sellerName=...`
- `PORT`, `SPRING_DATASOURCE_*`, `CORE_API_*`
- `ddl-auto=validate`, Flyway `V1__create_sales.sql`
- read-only reporting, private service, safe errors
- `Dockerfile`, [`core-api/README.md`](./core-api/README.md)

### `ai-api`
Python + FastAPI cloud-compatible voice service.

- `WSS /ws`, `GET /health`, `GET /`, `/static`
- browser mic → VAD → `faster-whisper` → LLM → `Piper`
- Groq `openai/gpt-oss-20b`, OpenAI-compatible `/v1/chat/completions`, tool calling
- only `get_current_time` + `get_daily_sales_report`
- `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `CORE_API_BASE_URL`, `CORE_API_TIMEOUT`, `CORE_API_API_KEY`, `CORE_API_AUTH_TOKEN`, `AI_API_AUTH_TOKEN`, `AI_*`, `PORT`
- `WHISPER_MODEL=small`, `WHISPER_LANGUAGE=en`, `PIPER_VOICE=en_US-lessac-medium`, British `en_GB-alan-medium`, `PIPER_VOICES_DIR`
- no external calendar; English UI/voice/prompts/errors
- `Dockerfile`, `.dockerignore`, [`ai-api/README.md`](./ai-api/README.md)

## Cloud deployment

Deploy `core-api` and `ai-api` as cloud web services with PostgreSQL.

- Use `HTTPS`, `WSS`, `PORT`.
- Keep `core-api` private/internal where supported.
- Set `CORE_API_BASE_URL=https://...`, `CORE_API_API_KEY`, `CORE_API_AUTH_TOKEN`, `CORE_API_REQUIRE_AUTH=true`, `CORE_API_CORS_ORIGINS`.
- Set `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-20b`, `LLM_API_KEY`, `AI_API_AUTH_TOKEN`, `AI_REQUIRE_AUTH=true`, `AI_WS_REQUIRE_ORIGIN=true`, `CORS_ORIGINS`, `PUBLIC_ORIGIN`.
- Configure PostgreSQL `SPRING_DATASOURCE_URL`, `SPRING_DATASOURCE_USERNAME`, `SPRING_DATASOURCE_PASSWORD`.
- No real secrets in repo, `.env`, Docker, Git, docs, frontend. `.gitignore`, `.dockerignore`.
- Provider hard budgets, rate limits, `AI_*`, `CORE_API_*`, `AI_KILL_SWITCH`, `AI_DISABLE_LLM`; see `SECURITY.md` and `PRIVACY.md`.

### `Render` cold starts

On `Render`, inactive services/processes can sleep. **The first call after inactivity may take longer to be processed**, because `ai-api`, `core-api`, and `STT`/`TTS` models may need to start again. First-call latency can exceed later calls; no response-time SLA is provided. Configure keep-alive or a paid always-on service externally if needed, and retry carefully without automatically repeating costly calls.

## Security / privacy

Public cloud deployments require `AI_API_AUTH_TOKEN`, `AI_REQUIRE_AUTH`, `CORE_API_AUTH_TOKEN`, `CORE_API_REQUIRE_AUTH`, `CORS_ORIGINS`, `WSS`, provider keys server-side, rate/cost limits, private `core-api`, safe logging, `CSP`, `HSTS`, and PostgreSQL credentials outside source. No `CORS` wildcard, no public database, no raw `PII` logs. `GET /health` is minimal. See `SECURITY.md`, `PRIVACY.md`. Synthetic seed data is not production data.

## License
MIT, see `LICENSE`.
