# SECURITY AUDIT

**Audit Date:** 2026-12-10
**Scope:** Backend API, ingestion, agent prompt boundary, portfolio enforcement, provider writes, and secret management.

| Control | Implementation | Verification Status |
|---|---|---|
| Prompt-Injection Isolation | `backend/app/security/sanitizer.py` (`inspect_and_sanitize_text`, `wrap_untrusted_content`) | PASS (`test_prompt_injection_detection_and_isolation`, `test_research_and_shock_e2e`) |
| File Upload Validation | `backend/app/security/validation.py` (`validate_upload_file`, extension + MIME + size) | PASS (`test_invalid_upload_rejected_by_api`) |
| Path Traversal Protection | `safe_resolve_within(upload_dir, safe_name)` in `routes.py` | PASS (Code inspection) |
| SQL Injection Prevention | Parameterized `?` bindings across all SQLite queries | PASS (Code inspection) |
| Secret Management | `pydantic-settings` via `.env`; `public_provider_status()` omits keys | PASS (`/api/health` smoke test) |
| CORS & Rate Limiting | `CORSMiddleware` + `RateLimitMiddleware` (120 req/min default) | PASS (Code inspection) |
| Server-Side Risk Limits | `backend/app/portfolio/engine.py` returns HTTP 422 on limit breach | PASS (`test_portfolio_limits_enforced_in_backend`) |
| No Real-Money Trading | Simulated SQLite paper accounts only; no brokerage integrations | PASS (Code inspection) |

## India Implementation Addendum (2026-12-10)

### Verified controls

- Provider credentials use server-side environment variables. Provider-health and agent-status responses omit credentials.
- All production mutating API routes require `SIFT_ADMIN_API_KEY` outside development/test, including provider writes, research execution, uploads, fixture loading, portfolio changes, shock submissions, and forecast resolution. Missing production configuration fails closed. The key is not placed in the frontend.
- The new external-data paths use parameterized SQLite queries. News titles are treated as untrusted text, sanitized, and isolated before agent use; publisher article bodies are not fetched.
- Production errors use generic API messages. Background research failures persist a safe status and log only the job identifier and exception type.
- Admin symbol/calendar verification is an operator attestation. SIFT does not fetch or independently validate the cited official page.

### Unresolved security risks

1. **No account-level authentication exists.** The shared admin key is not an end-user identity or role system. The browser intentionally does not store or send it, so production UI writes need a future authenticated server-side access design. Do not expose this service publicly yet.
2. The admin key must be configured as a high-entropy secret in production; provider/data mutations remain unavailable when it is absent.
3. Rate limiting is process-local; it is not a shared production quota across multiple workers or instances.
4. No production penetration test, external security review, or deployment-with-secrets test was performed.

**Overall status: PARTIAL / NOT READY FOR PUBLIC EXPOSURE.** The added controls pass focused tests, but the authentication gap is material.
