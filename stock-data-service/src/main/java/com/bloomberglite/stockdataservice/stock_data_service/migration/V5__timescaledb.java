package com.bloomberglite.stockdataservice.stock_data_service.migration;

import org.flywaydb.core.api.migration.BaseJavaMigration;
import org.flywaydb.core.api.migration.Context;

import java.sql.Statement;

/**
 * Flyway Java migration for TimescaleDB setup.
 * Must be a Java migration (not SQL) because create_hypertable with migrate_data
 * cannot run inside a transaction, and Flyway Community only supports
 * canExecuteInTransaction=false via Java migrations.
 */
public class V5__timescaledb extends BaseJavaMigration {

    @Override
    public boolean canExecuteInTransaction() {
        return false;
    }

    @Override
    public void migrate(Context context) throws Exception {
        try (Statement stmt = context.getConnection().createStatement()) {
            // Install TimescaleDB extension (no-op if already installed)
            stmt.execute("CREATE EXTENSION IF NOT EXISTS timescaledb");

            // Convert daily_prices to a hypertable partitioned by date in 3-month chunks
            // migrate_data => true safely handles any existing rows
            // if_not_exists => true makes this idempotent
            stmt.execute("""
                SELECT create_hypertable(
                    'daily_prices',
                    'date',
                    migrate_data => true,
                    chunk_time_interval => INTERVAL '3 months',
                    if_not_exists => true
                )
                """);
        }
    }
}
