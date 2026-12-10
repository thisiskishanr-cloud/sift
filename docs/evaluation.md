# SIFT Evaluation & Testing

- **Backend Tests (`backend/tests/`)**:
  - `test_ingestion.py`: CSV/JSON/TXT parsing, invalid file rejection, company search filtering.
  - `test_verification_and_security.py`: Prompt-injection detection/isolation, citation resolution, unsupported claim rejection, contradiction detection.
  - `test_forecasting_and_portfolio.py`: Probability normalization, multiclass Brier score, calibration summary, backend portfolio risk-limit enforcement.
  - `test_research_and_shock_e2e.py`: Full end-to-end API flow from fixture loading through 5-agent research, verification, forecast resolution, and Market Shock Lab rerun diffing.
- **Frontend Tests (`frontend/tests/`)**:
  - `pages.test.tsx`: Vitest + React Testing Library tests covering Overview Dashboard empty/unconfigured states, Evidence Vault, Threat Monitor, and Market Shock Lab presets.
