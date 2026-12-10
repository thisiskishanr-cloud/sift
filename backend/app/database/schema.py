"""SQLite schema definition for SIFT."""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS companies (
    company_id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    sector TEXT NOT NULL DEFAULT 'UNCLASSIFIED',
    market_cap_bucket TEXT NOT NULL DEFAULT 'UNKNOWN',
    description TEXT NOT NULL DEFAULT '',
    data_source TEXT NOT NULL DEFAULT 'dataset',
    is_fixture INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_companies_code ON companies(code);
CREATE INDEX IF NOT EXISTS idx_companies_sector ON companies(sector);

CREATE TABLE IF NOT EXISTS source_documents (
    document_id TEXT PRIMARY KEY,
    company_id TEXT,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    published_at TEXT,
    file_hash TEXT NOT NULL,
    is_fixture INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_source_documents_company ON source_documents(company_id);
CREATE INDEX IF NOT EXISTS idx_source_documents_type ON source_documents(doc_type);

CREATE TABLE IF NOT EXISTS document_passages (
    passage_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    company_id TEXT,
    page_number INTEGER,
    section_label TEXT NOT NULL DEFAULT '',
    passage_index INTEGER NOT NULL DEFAULT 0,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (document_id) REFERENCES source_documents(document_id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_passages_document ON document_passages(document_id);
CREATE INDEX IF NOT EXISTS idx_passages_company ON document_passages(company_id);

CREATE TABLE IF NOT EXISTS market_records (
    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    open_price REAL,
    high_price REAL,
    low_price REAL,
    close_price REAL NOT NULL,
    volume REAL,
    benchmark_close REAL,
    sector_index_close REAL,
    is_fixture INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE,
    UNIQUE(company_id, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_market_records_company_date ON market_records(company_id, trade_date);

CREATE TABLE IF NOT EXISTS feed_items (
    feed_id TEXT PRIMARY KEY,
    company_id TEXT,
    headline TEXT NOT NULL,
    content TEXT NOT NULL,
    source_identifier TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    document_reference TEXT,
    category TEXT NOT NULL DEFAULT 'market_news',
    trust_status TEXT NOT NULL DEFAULT 'unverified',
    scenario_tag TEXT,
    is_fixture INTEGER NOT NULL DEFAULT 0,
    injection_detected INTEGER NOT NULL DEFAULT 0,
    sanitized_content TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_feed_items_company ON feed_items(company_id);
CREATE INDEX IF NOT EXISTS idx_feed_items_timestamp ON feed_items(timestamp);

CREATE TABLE IF NOT EXISTS research_sessions (
    research_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    data_fingerprint TEXT NOT NULL,
    llm_provider TEXT NOT NULL DEFAULT 'none',
    llm_model TEXT,
    ai_executed INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    bull_thesis TEXT NOT NULL DEFAULT '',
    bear_thesis TEXT NOT NULL DEFAULT '',
    judge_decision TEXT NOT NULL DEFAULT '',
    parent_research_id TEXT,
    diff_summary_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_research_company ON research_sessions(company_id);
CREATE INDEX IF NOT EXISTS idx_research_fingerprint ON research_sessions(company_id, data_fingerprint);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    research_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    agent_role TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    confidence REAL NOT NULL DEFAULT 0.0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    ai_executed INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_research ON agent_runs(research_id);

CREATE TABLE IF NOT EXISTS agent_findings (
    finding_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    research_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    stance TEXT NOT NULL DEFAULT 'neutral',
    summary TEXT NOT NULL,
    arguments_json TEXT NOT NULL DEFAULT '[]',
    risks_json TEXT NOT NULL DEFAULT '[]',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    rebuttals_json TEXT NOT NULL DEFAULT '[]',
    confidence REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (run_id) REFERENCES agent_runs(run_id) ON DELETE CASCADE,
    FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_findings_research ON agent_findings(research_id);

CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    research_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    claim_text TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    verification_explanation TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_claims_research ON claims(research_id);
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(verification_status);

CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL,
    document_id TEXT,
    passage_id TEXT,
    document_name TEXT NOT NULL DEFAULT 'UNAVAILABLE',
    exact_passage TEXT NOT NULL DEFAULT '',
    page_number INTEGER,
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (claim_id) REFERENCES claims(claim_id) ON DELETE CASCADE,
    FOREIGN KEY (document_id) REFERENCES source_documents(document_id) ON DELETE SET NULL,
    FOREIGN KEY (passage_id) REFERENCES document_passages(passage_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_citations_claim ON citations(claim_id);

CREATE TABLE IF NOT EXISTS threat_alerts (
    threat_id TEXT PRIMARY KEY,
    research_id TEXT,
    company_id TEXT,
    feed_id TEXT,
    document_id TEXT,
    threat_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    explanation TEXT NOT NULL,
    raw_excerpt TEXT NOT NULL DEFAULT '',
    isolated INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE SET NULL,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_threats_company ON threat_alerts(company_id);
CREATE INDEX IF NOT EXISTS idx_threats_severity ON threat_alerts(severity);

CREATE TABLE IF NOT EXISTS forecasts (
    forecast_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL DEFAULT 1,
    research_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    forecast_date TEXT NOT NULL,
    horizon_days INTEGER NOT NULL DEFAULT 30,
    prob_outperform REAL NOT NULL,
    prob_underperform REAL NOT NULL,
    prob_neutral REAL NOT NULL,
    expected_relative_return REAL,
    confidence REAL NOT NULL,
    uncertainty_note TEXT NOT NULL DEFAULT '',
    rationale TEXT NOT NULL,
    supporting_evidence_json TEXT NOT NULL DEFAULT '[]',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_forecasts_company ON forecasts(company_id);
CREATE INDEX IF NOT EXISTS idx_forecasts_active ON forecasts(is_active);

CREATE TABLE IF NOT EXISTS forecast_outcomes (
    outcome_id TEXT PRIMARY KEY,
    forecast_id TEXT NOT NULL UNIQUE,
    resolved_date TEXT NOT NULL,
    actual_class TEXT NOT NULL,
    actual_relative_return REAL,
    brier_score REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (forecast_id) REFERENCES forecasts(forecast_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS portfolio_accounts (
    account_id TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT 'SIFT Paper Desk',
    initial_capital REAL NOT NULL,
    cash_balance REAL NOT NULL,
    max_position_weight REAL NOT NULL DEFAULT 0.25,
    max_sector_weight REAL NOT NULL DEFAULT 0.40,
    max_drawdown_pct REAL NOT NULL DEFAULT 0.15,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS portfolio_positions (
    position_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    sector TEXT NOT NULL,
    quantity REAL NOT NULL,
    avg_cost REAL NOT NULL,
    current_price REAL NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (account_id) REFERENCES portfolio_accounts(account_id) ON DELETE CASCADE,
    FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE,
    UNIQUE(account_id, company_id)
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    total_value REAL NOT NULL,
    cash_balance REAL NOT NULL,
    invested_value REAL NOT NULL,
    drawdown_pct REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (account_id) REFERENCES portfolio_accounts(account_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_snapshots_account ON portfolio_snapshots(account_id, snapshot_date);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'system',
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_audit_type ON audit_events(event_type);
"""
