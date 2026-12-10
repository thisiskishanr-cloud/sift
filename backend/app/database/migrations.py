"""Versioned, additive SQLite migrations for SIFT."""

import sqlite3

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS market_instruments (
            instrument_id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            exchange TEXT NOT NULL CHECK (exchange IN ('NSE', 'BSE')),
            symbol TEXT NOT NULL,
            company_name TEXT NOT NULL,
            isin TEXT,
            alpha_vantage_symbol TEXT,
            currency TEXT NOT NULL DEFAULT 'INR' CHECK (currency = 'INR'),
            mapping_source TEXT NOT NULL,
            mapping_verified INTEGER NOT NULL DEFAULT 0 CHECK (mapping_verified IN (0, 1)),
            is_primary INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE,
            UNIQUE(exchange, symbol)
        );
        CREATE INDEX IF NOT EXISTS idx_market_instruments_company
            ON market_instruments(company_id);
        CREATE INDEX IF NOT EXISTS idx_market_instruments_isin
            ON market_instruments(isin);

        CREATE TABLE IF NOT EXISTS market_bars (
            bar_id INTEGER PRIMARY KEY AUTOINCREMENT,
            instrument_id TEXT NOT NULL,
            interval TEXT NOT NULL DEFAULT '1d',
            trade_date TEXT NOT NULL,
            open_price REAL,
            high_price REAL,
            low_price REAL,
            close_price REAL NOT NULL CHECK (close_price > 0),
            adjusted_close REAL,
            volume REAL CHECK (volume IS NULL OR volume >= 0),
            provider_name TEXT NOT NULL,
            source_timestamp TEXT,
            retrieved_at TEXT NOT NULL,
            feed_type TEXT NOT NULL CHECK (feed_type IN ('live', 'delayed', 'historical', 'unavailable')),
            is_fixture INTEGER NOT NULL DEFAULT 0 CHECK (is_fixture IN (0, 1)),
            FOREIGN KEY (instrument_id) REFERENCES market_instruments(instrument_id) ON DELETE CASCADE,
            UNIQUE(instrument_id, interval, trade_date, provider_name)
        );
        CREATE INDEX IF NOT EXISTS idx_market_bars_instrument_date
            ON market_bars(instrument_id, interval, trade_date);

        CREATE TABLE IF NOT EXISTS index_bars (
            index_bar_id INTEGER PRIMARY KEY AUTOINCREMENT,
            index_code TEXT NOT NULL,
            exchange TEXT NOT NULL CHECK (exchange IN ('NSE', 'BSE')),
            trade_date TEXT NOT NULL,
            open_value REAL,
            high_value REAL,
            low_value REAL,
            close_value REAL NOT NULL CHECK (close_value > 0),
            volume REAL CHECK (volume IS NULL OR volume >= 0),
            provider_name TEXT NOT NULL,
            source_timestamp TEXT,
            retrieved_at TEXT NOT NULL,
            feed_type TEXT NOT NULL CHECK (feed_type IN ('live', 'delayed', 'historical', 'unavailable')),
            UNIQUE(index_code, exchange, trade_date, provider_name)
        );
        CREATE INDEX IF NOT EXISTS idx_index_bars_code_date
            ON index_bars(index_code, trade_date);

        CREATE TABLE IF NOT EXISTS company_aliases (
            alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            alias TEXT NOT NULL,
            alias_type TEXT NOT NULL DEFAULT 'name',
            source_name TEXT NOT NULL,
            verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
            FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE,
            UNIQUE(company_id, alias)
        );
        CREATE INDEX IF NOT EXISTS idx_company_aliases_text
            ON company_aliases(alias COLLATE NOCASE);

        CREATE TABLE IF NOT EXISTS news_articles (
            article_id TEXT PRIMARY KEY,
            provider_name TEXT NOT NULL,
            provider_article_id TEXT,
            canonical_url TEXT,
            url_hash TEXT NOT NULL DEFAULT '',
            headline TEXT NOT NULL,
            publisher TEXT NOT NULL,
            published_at TEXT,
            provider_seen_at TEXT,
            retrieved_at TEXT NOT NULL,
            company_id TEXT,
            sector TEXT,
            content_excerpt TEXT NOT NULL DEFAULT '',
            relevance_score REAL NOT NULL DEFAULT 0,
            relevance_reasons_json TEXT NOT NULL DEFAULT '[]',
            content_extraction_permitted INTEGER NOT NULL DEFAULT 0
                CHECK (content_extraction_permitted IN (0, 1)),
            article_type TEXT NOT NULL DEFAULT 'unknown'
                CHECK (article_type IN ('news', 'commentary', 'opinion', 'unknown')),
            sentiment_label TEXT NOT NULL DEFAULT 'unknown'
                CHECK (sentiment_label IN ('positive', 'neutral', 'negative', 'mixed', 'unknown')),
            sentiment_score REAL,
            verification_state TEXT NOT NULL DEFAULT 'unverified'
                CHECK (verification_state IN ('verified', 'partially_verified', 'unverified', 'flagged')),
            duplicate_of TEXT,
            is_stale INTEGER NOT NULL DEFAULT 0 CHECK (is_stale IN (0, 1)),
            language TEXT,
            is_fixture INTEGER NOT NULL DEFAULT 0 CHECK (is_fixture IN (0, 1)),
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE SET NULL,
            FOREIGN KEY (duplicate_of) REFERENCES news_articles(article_id) ON DELETE SET NULL,
            UNIQUE(provider_name, provider_article_id)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_news_url_hash
            ON news_articles(url_hash) WHERE url_hash <> '';
        CREATE INDEX IF NOT EXISTS idx_news_company_published
            ON news_articles(company_id, published_at);
        CREATE INDEX IF NOT EXISTS idx_news_retrieved
            ON news_articles(retrieved_at);
        CREATE INDEX IF NOT EXISTS idx_news_freshness
            ON news_articles(is_stale, verification_state);

        CREATE TABLE IF NOT EXISTS provider_health (
            provider_name TEXT PRIMARY KEY,
            provider_kind TEXT NOT NULL,
            status TEXT NOT NULL CHECK (
                status IN ('available', 'degraded', 'unavailable', 'credentials_required', 'license_required', 'not_tested')
            ),
            message TEXT NOT NULL,
            last_checked_at TEXT,
            last_success_at TEXT,
            latest_data_at TEXT,
            feed_type TEXT NOT NULL DEFAULT 'unavailable'
                CHECK (feed_type IN ('live', 'delayed', 'historical', 'unavailable')),
            latency_ms INTEGER,
            details_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS provider_sync_state (
            provider_name TEXT NOT NULL,
            resource_key TEXT NOT NULL,
            last_synced_at TEXT,
            last_success_at TEXT,
            latest_data_at TEXT,
            status TEXT NOT NULL DEFAULT 'not_tested',
            error_type TEXT,
            PRIMARY KEY(provider_name, resource_key)
        );

        CREATE TABLE IF NOT EXISTS provider_request_events (
            request_id TEXT PRIMARY KEY,
            provider_name TEXT NOT NULL,
            requested_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_provider_request_events_recent
            ON provider_request_events(provider_name, requested_at);

        CREATE TABLE IF NOT EXISTS ai_usage (
            usage_id TEXT PRIMARY KEY,
            research_id TEXT,
            purpose TEXT NOT NULL,
            provider_name TEXT NOT NULL,
            model_name TEXT,
            input_tokens INTEGER NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
            output_tokens INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
            total_tokens INTEGER NOT NULL DEFAULT 0 CHECK (total_tokens >= 0),
            elapsed_ms INTEGER NOT NULL DEFAULT 0 CHECK (elapsed_ms >= 0),
            cache_hit INTEGER NOT NULL DEFAULT 0 CHECK (cache_hit IN (0, 1)),
            succeeded INTEGER NOT NULL DEFAULT 0 CHECK (succeeded IN (0, 1)),
            error_type TEXT,
            request_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (research_id) REFERENCES research_sessions(research_id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ai_usage_research
            ON ai_usage(research_id, created_at);

        CREATE TABLE IF NOT EXISTS research_jobs (
            job_id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
            request_json TEXT NOT NULL,
            result_json TEXT,
            error_message TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            started_at TEXT,
            completed_at TEXT,
            FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_research_jobs_status_created
            ON research_jobs(status, created_at);

        CREATE TABLE IF NOT EXISTS exchange_holidays (
            exchange TEXT NOT NULL CHECK (exchange IN ('NSE', 'BSE')),
            holiday_date TEXT NOT NULL,
            holiday_name TEXT NOT NULL,
            source_url TEXT NOT NULL,
            verified_at TEXT NOT NULL,
            calendar_year INTEGER NOT NULL,
            PRIMARY KEY(exchange, holiday_date)
        );

        CREATE TABLE IF NOT EXISTS forecast_model_runs (
            model_run_id TEXT PRIMARY KEY,
            model_name TEXT NOT NULL,
            model_version TEXT NOT NULL,
            instrument_id TEXT NOT NULL,
            horizon_sessions INTEGER NOT NULL CHECK (horizon_sessions IN (1, 5, 20)),
            train_start TEXT NOT NULL,
            train_end TEXT NOT NULL,
            validation_start TEXT NOT NULL,
            validation_end TEXT NOT NULL,
            test_start TEXT NOT NULL,
            test_end TEXT NOT NULL,
            sample_count INTEGER NOT NULL CHECK (sample_count >= 0),
            brier_score REAL,
            calibration_error REAL,
            created_at TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY (instrument_id) REFERENCES market_instruments(instrument_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_forecast_model_runs_instrument
            ON forecast_model_runs(instrument_id, horizon_sessions, created_at);

        CREATE TABLE IF NOT EXISTS model_forecasts (
            model_forecast_id TEXT PRIMARY KEY,
            model_run_id TEXT,
            instrument_id TEXT NOT NULL,
            forecast_at TEXT NOT NULL,
            target_date TEXT NOT NULL,
            horizon_sessions INTEGER NOT NULL CHECK (horizon_sessions IN (1, 5, 20)),
            prob_rise REAL NOT NULL CHECK (prob_rise BETWEEN 0 AND 1),
            prob_stable REAL NOT NULL CHECK (prob_stable BETWEEN 0 AND 1),
            prob_fall REAL NOT NULL CHECK (prob_fall BETWEEN 0 AND 1),
            source_max_timestamp TEXT NOT NULL,
            confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
            rationale TEXT NOT NULL,
            feature_summary_json TEXT NOT NULL DEFAULT '{}',
            model_name TEXT NOT NULL,
            model_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (model_run_id) REFERENCES forecast_model_runs(model_run_id) ON DELETE SET NULL,
            FOREIGN KEY (instrument_id) REFERENCES market_instruments(instrument_id) ON DELETE CASCADE,
            CHECK (abs(prob_rise + prob_stable + prob_fall - 1.0) < 0.00001)
        );
        CREATE INDEX IF NOT EXISTS idx_model_forecasts_instrument_date
            ON model_forecasts(instrument_id, forecast_at);

        CREATE TABLE IF NOT EXISTS model_forecast_outcomes (
            outcome_id TEXT PRIMARY KEY,
            model_forecast_id TEXT NOT NULL UNIQUE,
            actual_class TEXT NOT NULL CHECK (actual_class IN ('rise', 'stable', 'fall')),
            actual_return REAL NOT NULL,
            resolved_at TEXT NOT NULL,
            brier_score REAL NOT NULL,
            FOREIGN KEY (model_forecast_id)
                REFERENCES model_forecasts(model_forecast_id) ON DELETE CASCADE
        );
        """,
    ),
    (
        2,
        """
        CREATE TABLE IF NOT EXISTS exchange_calendar_imports (
            exchange TEXT NOT NULL CHECK (exchange IN ('NSE', 'BSE')),
            calendar_year INTEGER NOT NULL,
            source_url TEXT NOT NULL,
            verified_at TEXT NOT NULL,
            verification_note TEXT NOT NULL,
            holiday_count INTEGER NOT NULL CHECK (holiday_count > 0),
            PRIMARY KEY(exchange, calendar_year)
        );
        """,
    ),
)


def apply_migrations(conn: sqlite3.Connection) -> None:
    """Apply each additive migration once while keeping the legacy schema intact."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    for version, sql in MIGRATIONS:
        applied = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (version,),
        ).fetchone()
        if applied:
            continue
        conn.executescript(sql)
        conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
