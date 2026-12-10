# Security Test Report

**Status date:** 2026-12-10

## Verified controls

- Backend tests pass for production write authorization, upload size/type/name validation, portfolio risk/history safeguards, provider health, and untrusted-content isolation.
- Production mutating endpoints require `SIFT_ADMIN_API_KEY`; missing production configuration fails closed. The key is not exposed to the frontend or status responses.
- CORS wraps the process-local rate limiter so browser clients receive CORS headers, including on HTTP 429 responses.
- External headline/document text is treated as untrusted data and never executed as instructions.
- SQLite statements use parameter binding; public errors avoid stack traces. CORS and process-local rate limiting are configured.
- The portfolio uses simulated local records only; no brokerage or real-money trading integration exists.

## Material limitations

- There is no account-level authentication, user identity, or role system. A shared admin key protects writes, but the browser intentionally does not store/send it. Production UI writes require a future authenticated server-side access layer.
- Rate limiting is process-local, not shared across instances.
- No penetration test, external security review, production secret deployment, or public deployment test was performed.

**Security verdict:** controls covered by automated tests pass, but **not ready for public production**. Do not expose the app publicly until authentication and deployment controls are addressed. See [SECURITY_AUDIT.md](./SECURITY_AUDIT.md).
