CREATE TABLE IF NOT EXISTS ingestion_log (
    id               BIGSERIAL PRIMARY KEY,
    job_name         VARCHAR(100)  NOT NULL,
    status           VARCHAR(20)   NOT NULL,   -- SUCCESS, FAILED, SKIPPED
    records_fetched  INT           DEFAULT 0,
    records_inserted INT           DEFAULT 0,
    error_message    TEXT,
    started_at       TIMESTAMPTZ   NOT NULL,
    completed_at     TIMESTAMPTZ
);

CREATE INDEX idx_ingestion_log_job_name  ON ingestion_log (job_name);
CREATE INDEX idx_ingestion_log_started_at ON ingestion_log (started_at DESC);
