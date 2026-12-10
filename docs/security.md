# SIFT Security Architecture

- **Prompt-Injection Isolation (`backend/app/security/sanitizer.py`)**: All incoming documents and market feed items are scanned against injection signatures (instruction overrides, role hijacking, fake `<system>` delimiters, credential exfiltration, risk-bypass directives). Untrusted text is neutralized and wrapped in `[BEGIN UNTRUSTED DATA ...]` boundaries.
- **No Unsanctioned Execution**: Text extracted from external documents or feeds is never executed or treated as system instructions.
- **File Upload Hardening (`backend/app/security/validation.py`)**: Enforces allowed extensions (`.csv`, `.json`, `.txt`, `.md`, `.pdf`), MIME-type checks, max file size (`SIFT_MAX_UPLOAD_MB`), filename sanitization, and `safe_resolve_within` path-traversal protection.
- **SQL Injection Prevention**: All SQLite queries use parameterized `?` bindings.
- **Secret Management**: Provider keys are read strictly from environment variables via `pydantic-settings` and never exposed in API responses, frontend code, or logs.
- **Rate Limiting & Audit Logging**: Sliding-window per-IP rate limiting (`RateLimitMiddleware`) and persistent `audit_events` logging for dataset ingestion, forecasts, portfolio trades, and Market Shock Lab submissions.
