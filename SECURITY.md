# Security

## Scope

Cloud-deployed MVP, **not a security certification or guarantee**. Public or indiscriminate use is not safe without deployment controls. `ai-api` calls private read-only `core-api`. Only `get_current_time` and `get_daily_sales_report` are exposed; no calendar, messaging, payment, scheduling, or external-action tools.

This document separates implemented source behavior, required configuration, and controls not applied. See `PRIVACY.md` and `README.md`.

## Implemented in source

### `ai-api`

- `AI_REQUIRE_AUTH=true`; `AI_API_AUTH_TOKEN`; `hmac.compare_digest`; empty token fails closed. `AI_REQUIRE_AUTH=false` disables auth.
- `WSS /ws`, secure cloud `HTTPS`, `PORT`, `Origin`, `AI_WS_REQUIRE_ORIGIN=true`, `CORS_ORIGINS`, `PUBLIC_ORIGIN`, `ALLOWED_ORIGINS`; no wildcard CORS; no token query. Auth/Origin before accepting. Browser `Sec-WebSocket-Protocol: voice-agent, auth.<token>`; non-browser `Authorization: Bearer`.
- Secure transport is required, **not enforced inside app**. Source has non-secure fallbacks; infrastructure must force `WSS`. CORS is not access control.
- No `CSRF` token or cookies. Read-only + explicit token + `Origin` + no mutations reduces CSWSH/CSRF risk; no general `CSRF` protection.
- `AI_KILL_SWITCH`, `AI_DISABLE_LLM`. No public `POST`, `GET /v1/models`, `GET /docs`, `GET /redoc`, `GET /openapi.json`; docs/OpenAPI disabled. `GET /health` returns `UP`; `GET /`, `/static`.
- `CSP`, `HSTS`, `X-Frame-Options=DENY`, `X-Content-Type-Options=nosniff`, `Referrer-Policy=no-referrer`, `Permissions-Policy`, `COOP`, `CORP`, `COEP`, `Cache-Control=no-store`, `Pragma=no-cache`, `X-XSS-Protection=0`, `microphone=(self)`. `object-src`, `base-uri`, `frame-ancestors`, `form-action`, `worker-src`, `media-src`, `connect-src`, `script-src`, `style-src`.
- **CSP is not maximally strict: `style-src` has `unsafe-inline`; `connect-src` has `ws: wss:`.** HSTS needs HTTPS; no `preload`. Headers do not guarantee no `XSS`. No `SRI`.
- Browser `textContent`, no `innerHTML`, safe `JSON.parse`, `Blob`, `URL.createObjectURL`, `revokeObjectURL`, malformed-frame handling, output `sanitize_for_tts`, limits, `sessionStorage`, no token query, no `localStorage`. `XSS` mitigation is not absolute. No third-party token sending by app.
- PCM16 16 kHz mono in memory; no audio persistence; in-memory `WAV`; no `barge-in`/`streaming`; `VAD`, half-duplex.
- Per-`WSS` `VoiceLLM.history`, separate, bounded `MAX_HISTORY`, `AI_MAX_HISTORY`, `clear_history`, `reset_budget`, `try/finally`, disconnect cleanup; no disk transcript/audio. Provider history is external processing. Agent shares only STT/TTS.

### `core-api`

- `CORE_API_REQUIRE_AUTH=true`; `CORE_API_AUTH_TOKEN`; `X-Core-Api-Key` or `Authorization: Bearer`; constant-time; empty token fails closed. `CORE_API_REQUIRE_AUTH=false` disables auth. `GET /health` public minimal.
- Matching server-side `CORE_API_API_KEY` or `CORE_API_AUTH_TOKEN`; not browser-exposed. `CORE_API_BASE_URL` trusted env; prefer private `core-api`. `CORE_API_TIMEOUT`.
- **Private networking is external, not enforced.** `OPTIONS` bypasses auth/rate in source. CORS is not auth. `CORE_API_CORS_ORIGINS`, no `*`, `GET`/`OPTIONS`, `Authorization`, `Content-Type`, `X-Core-Api-Key`. `X-Forwarded-For` not trusted. No `CSRF`, cookies, mutations.
- `@Transactional(readOnly=true)`, `GET`-only sales, safe errors `server.error.include-*`, no raw SQL/error/stack/secret, no PII logs, bounded inputs/ranges, `CORE_API_MAX_REQUEST_BYTES`, `CORE_API_RATE_LIMIT_PER_MINUTE`, `CORE_API_*`, `PORT`, security headers, no-store. No external action.
- `CORE_API_RATE_LIMIT_PER_MINUTE`, `CORE_API_MAX_REQUEST_BYTES`, `spring.datasource.hikari`, `CORE_API_TIMEOUT`, `MAX_CORE_API_RESPONSE_BYTES`. Rate limit in-memory per process. **No `RLS`, no `CSRF`, no wildcard.**
- `SPRING_DATASOURCE_*`, `POSTGRES_*`, non-demo production credentials, `PORT`, `ddl-auto=validate`, `spring.jpa.open-in-view=false`, Flyway `spring.flyway.enabled=true`, `spring.flyway.locations`, `spring.flyway.validate-on-migrate=true`, `baseline-on-migrate`, `V1__create_sales.sql`, `spring-boot-starter-validation`.
- **`ddl-auto=validate` is not write prevention. No `RLS`, DB `SSL`, `PITR`, backups, restoration, read-only DB role, PostgreSQL network/TLS setup is applied.** Use dedicated read-only DB role and external backups/TLS. Synthetic seed not production. No production `postgres/postgres`. `Flyway` is not `RLS`.
- `CORE_API_HTTP_LOGGING=false`; optional logs only `method`,`URI`,`status`, no body/query/header/secret/remote. `CORE_API_HTTP_LOGGING=true` possible. No PII app logs. External DB/cloud/proxy/provider logs not controlled.

### `SQL injection`, `SSRF`, prompt injection

- No SQL concatenation; Spring Data JPA/Hibernate parameterized named parameters `:date`, `:from`, `:to`, `:sellerName`; `LocalDate`; `@DateTimeFormat`; `@RequestParam`; `YYYY-MM-DD`; `date`/`from`/`to`/`productType`/`sellerName`/`limit` checks; `MAX_ITEMS_LIMIT`, `MAX_SELLER_RANGE_DAYS`, `MAX_PRODUCT_TYPE_LENGTH`, `MAX_SELLER_LENGTH`. No `@NotNull` claim. **Prevents SQL injection, not absence of SQL.**
- `SSRF`: `get_daily_sales_report(date)` only; no URL/method/header/base-URL/API-key/SQL/body/extra; no arbitrary `httpx`; trusted `CORE_API_BASE_URL`; fixed `GET /api/reports/sales/daily`; `params={"date":...}`; `trust_env=false`; `follow_redirects=false`; `verify=True`; `CORE_API_TIMEOUT`; max connections; `MAX_CORE_API_RESPONSE_BYTES=64_000`; no redirects. Other endpoints not called by tool. `CORE_API_BASE_URL` misconfiguration remains risk.
- Prompt injection: `SYSTEM_PROMPT`, `UNTRUSTED DATA`, no instructions from speech/transcripts/tool results, no secret/tool/base-URL changes, no other actions. `TOOLS_SPEC`, `TOOL_REGISTRY`, `execute_tool`, `additionalProperties=false`, `required`, `pattern`, `minLength`, `maxLength`, valid date, arg `2048`, `MAX_TOOL_RESULT_CHARS`, `AI_MAX_TOOL_RESULT_CHARS`, `AI_MAX_TOOL_ITERATIONS`, `AI_MAX_TOOL_CALLS`, `AI_MAX_INPUT_CHARS`, `AI_MAX_OUTPUT_CHARS`, `LLM_MAX_TOKENS`, `AI_MAX_HISTORY`; no `exec`/`eval`, unknown tools, raw secret output. Not absolute. `get_current_time`, `get_daily_sales_report`, no `schedule`.
- `sanitize_for_tts`, no `markdown`, `HTML`, `SSML`, `URL`, raw `JSON`, `MAX_OUTPUT_CHARS`; no PII redaction. Safe rendering separate.

### Limits, `DoS`, `asyncio`, provider cost

- `AI_RATE_LIMIT_PER_MINUTE`, `AI_GLOBAL_RATE_LIMIT_PER_MINUTE`, `AI_DAILY_QUOTA`, `AI_GLOBAL_DAILY_QUOTA`, `AI_MAX_SESSIONS`, `AI_MAX_TURNS_PER_SESSION`, `AI_MAX_MESSAGES_PER_SESSION`, `AI_MAX_MESSAGES_PER_MINUTE`, `AI_MAX_SESSION_BYTES`, `AI_MAX_WS_MESSAGE_BYTES`, `AI_MAX_PCM_CHUNK_BYTES`, `AI_MAX_UTTERANCE_BYTES`, `AI_MAX_UTTERANCE_SECONDS`, `AI_MAX_SPEECH_SECONDS`, `AI_SESSION_MAX_SECONDS`, `AI_SESSION_IDLE_SECONDS`, `AI_MAX_INPUT_CHARS`, `AI_MAX_OUTPUT_CHARS`, cleanup.
- `AI_MAX_CONCURRENT_PROCESSING`, `asyncio.Semaphore`, serialized STT/TTS, `asyncio.Lock`, `asyncio.to_thread`, `asyncio.wait_for`, `AI_PROCESSING_TIMEOUT_SECONDS`, `STT_TIMEOUT_SECONDS`, `LLM_TIMEOUT_SECONDS`, `TTS_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `429`,`413`,`401`,`1008`,`1003`,`1011`.
- `AI_MAX_LLM_REQUESTS_PER_SESSION`, `AI_LLM_REQUESTS_PER_MINUTE`, `AI_LLM_DAILY_REQUEST_CAP`, `AI_LLM_GLOBAL_REQUESTS_PER_MINUTE`, `AI_LLM_GLOBAL_DAILY_REQUEST_CAP`, `LLM_DAILY_REQUEST_CAP`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT_SECONDS`, `AI_KILL_SWITCH`, `AI_DISABLE_LLM`, `AI_*`, `LLM_*`. `LLM_DAILY_REQUEST_CAP` is per `VoiceLLM`/session. Globals per process. **No provider hard budget.** `LLM_MAX_RETRIES` can increase usage.
- `CORE_API_RATE_LIMIT_PER_MINUTE`, `CORE_API_MAX_REQUEST_BYTES`, `CORE_API_TIMEOUT`, Hikari `spring.datasource.hikari`. Core/app limits in-memory per process; restart reset; not distributed.

### Secrets, `PII`, logging, supply chain

- No real secrets intentionally committed. `.gitignore` `.env`, `.env.*`, `*.env.local`, `*.env.*.local`, `!.env.example`, caches/models/artifacts/logs; `.dockerignore`. `.env.example` placeholders. **`.env` ignored, not guaranteed empty; don't publish/log/image it.** No `.env` in cloud required. No secret-manager, `Git` history scanner, `scan`, `SBOM`. Rotate exposed keys. `MIT`,`LICENSE` not safety.
- `LLM_API_KEY`, `CORE_API_AUTH_TOKEN`, `CORE_API_API_KEY`, `AI_API_AUTH_TOKEN`, `SPRING_DATASOURCE_*`, `POSTGRES_*`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_*`, `RENDER` not hardcoded/needed. `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_MODEL=openai/gpt-oss-20b`, `LLM_API_KEY`, `not-set` fallback not security. `Groq`. Provider key server-side. `LLM_*`, `CORE_API_*`.
- `ai-api` no audio/PCM/WAV/transcript/STT/LLM/user/token/X-Core/API key/POSTGRES/PII/provider-payload logs. `core-api` no raw PII/secret/body/query logs. Generic errors. No raw `PII` app logs. **External cloud/provider/DB logs, redaction, retention not controlled.**
- `DPA`, `ZDR`, `no-training`, `retention`, `region`, `subprocessors`, `privacy`, `terms`, provider settings external. `render`,`Render`,`Groq`,`Postgres`,`cloud`,`WAF`,`DDoS`. `CORE_API_HTTP_LOGGING`. `CSP`,`HSTS`,`CORS`,`CSRF`,`WSS`,`HTTPS`,`SQL`,`SQL injection`,`SSRF`,`XSS`,`PII`,`DoS`,`asyncio`,`STT`,`TTS`,`Piper`,`faster-whisper`,`PostgreSQL`,`Flyway`,`mvn`,`SBOM`,`scan`,`SameSite`. No guarantee.
- `pip-audit`, `mvn dependency-check`, `gitleaks`, `trufflehog`, `scan`, `SBOM`, signing/provenance, license checks, `Git` history cleanup recommended; not applied. `mvn test` not scanning. `PRIVACY`,`SECURITY`,`README`,`GET /health`,`PORT`.

## Required cloud configuration; not applied by source

- `HTTPS`,`WSS`,`PORT`,`Origin`,`CORS` allowlist, private `core-api`, `CORE_API_BASE_URL`,`CORE_API_REQUIRE_AUTH=true`,`CORE_API_AUTH_TOKEN`,`CORE_API_API_KEY`,`CORE_API_CORS_ORIGINS`,`CORE_API_TIMEOUT`,`CORE_API_RATE_LIMIT_PER_MINUTE`,`CORE_API_MAX_REQUEST_BYTES`,`CORE_API_HTTP_LOGGING=false`,`AI_REQUIRE_AUTH=true`,`AI_API_AUTH_TOKEN`,`AI_WS_REQUIRE_ORIGIN=true`,`CORS_ORIGINS`,`PUBLIC_ORIGIN`,`AI_KILL_SWITCH`,`AI_DISABLE_LLM`,`LLM_*`,`SPRING_DATASOURCE_*`,`POSTGRES`,`POSTGRES_*`,`SPRING_DATASOURCE_URL`,`SPRING_DATASOURCE_USERNAME`,`SPRING_DATASOURCE_PASSWORD`.
- Cloud secret manager. `LLM_API_KEY` server-only. `AI_REQUIRE_AUTH`/`CORE_API_REQUIRE_AUTH` defaults don't replace non-empty secrets. `AI_REQUIRE_AUTH=false`, `CORE_API_REQUIRE_AUTH=false`, `AI_WS_REQUIRE_ORIGIN=false`, `CORE_API_HTTP_LOGGING=true`, empty secrets, wildcard CORS unsafe; don't use publicly.
- **`WAF`, `DDoS`, abuse detection, edge `CAPTCHA`, hard provider budgets/quotas, `render` budgets, global cost caps, distributed/shared multi-instance rate limiting, `multi-instance`, persistent shared state, provider `no-training`, `ZDR`, `DPA`, `retention`, `region`, `subprocessors`, `Render` sleep/cold-start controls not in source.** App limits per process. Provider hard budget + `WAF`/`DDoS` required.
- **No `RLS`, DB `SSL`, `PITR`, backups, `backup`, `retention`, restoration, read-only DB role, PostgreSQL network restrictions, DB audit.** External. No `RLS`, no `SSL`, no `PITR`, no `backup`. No DB `CSRF`.
- **Supply-chain scanning not automatic:** `pip-audit`, `mvn dependency-check`, `gitleaks`, `trufflehog`, `scan`, `SBOM`, signing/provenance, license checks, `Git` history cleanup. No `SBOM`, no clean-history claim.
- No `CSRF`, `CSWSH`, `SQL injection`, `SSRF`, `XSS`, `PII`, `DPA`, `ZDR`, `no-training`, `schedule`, `WAF`, `DDoS`, `RLS`, `PITR`, `backup`, `SSL`, `SBOM`, `scan`, or total guarantee. Unlisted concepts not guaranteed. No indiscriminate public use.

## Non-production fallbacks and optional unsafe states

Source has local/non-secure fallbacks, including empty/wildcard CORS fallback, local-origin CORS, non-TLS `CORE_API_BASE_URL`, local database configuration, demo database credentials, default `PORT`, `not-set`, and optional disabled auth/origin/logging states. **Public cloud must override with explicit secure values.**

## `Render` cold starts

On `Render`, **inactive services/processes can sleep**. First request after inactivity may take longer; app/model `STT`/`TTS` startup, `core-api`, database wake-up can add latency. First call may be slow. No response-time SLA. Use external keep-alive/paid always-on if needed; retry carefully, especially `LLM`/costly calls. No change to auth/data protection. `Render`,`render`,`PORT`,`HTTPS`,`WSS`. See `README.md`.

## Reporting

Report vulnerabilities privately to maintainer/security contact. No secrets, tokens, PII, audio, transcripts, DB credentials, provider payloads. No responder address, bounty, SLA.
