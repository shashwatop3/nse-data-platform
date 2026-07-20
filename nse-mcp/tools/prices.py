from db import execute_readonly_sql


def register(mcp):

    @mcp.tool()
    def get_price_history(symbol: str, from_date: str, to_date: str) -> str:
        """
        Get daily OHLCV price history for a stock by NSE symbol.
        Dates must be in YYYY-MM-DD format. Returns up to 252 trading days.

        Example: get_price_history("TCS", "2024-01-01", "2024-12-31")
        """
        sql = f"""
            SELECT d.date, d.open, d.high, d.low, d.close, d.volume,
                   ROUND(((d.close - LAG(d.close) OVER (ORDER BY d.date)) / NULLIF(LAG(d.close) OVER (ORDER BY d.date), 0)) * 100, 2) AS pct_change
            FROM daily_prices d
            JOIN stocks s ON s.id = d.stock_id
            WHERE s.symbol = '{symbol.upper()}'
              AND d.date BETWEEN '{from_date}' AND '{to_date}'
            ORDER BY d.date DESC
            LIMIT 252
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_weekly_ohlcv(symbol: str, months: int = 6) -> str:
        """
        Get weekly OHLCV candlestick data for a stock.
        Uses time_bucket aggregation (requires TimescaleDB, falls back gracefully).
        months: how many months of history to fetch (default 6).

        Example: get_weekly_ohlcv("INFY", 12)
        """
        sql = f"""
            SELECT
                date_trunc('week', d.date)::date AS week_start,
                MIN(d.date) AS first_trading_day,
                (array_agg(d.open ORDER BY d.date ASC))[1] AS open,
                MAX(d.high) AS high,
                MIN(d.low) AS low,
                (array_agg(d.close ORDER BY d.date DESC))[1] AS close,
                SUM(d.volume) AS volume
            FROM daily_prices d
            JOIN stocks s ON s.id = d.stock_id
            WHERE s.symbol = '{symbol.upper()}'
              AND d.date >= CURRENT_DATE - INTERVAL '{months} months'
            GROUP BY date_trunc('week', d.date)
            ORDER BY week_start DESC
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_volume_spikes(symbol: str, months: int = 3, multiplier: float = 2.0) -> str:
        """
        Find days where trading volume was unusually high (volume spikes).
        multiplier: flag days where volume > multiplier * 20-day avg volume (default 2x).

        Example: get_volume_spikes("RELIANCE", 6, 3.0)
        """
        sql = f"""
            WITH vol_avg AS (
                SELECT
                    d.date, d.close, d.volume,
                    AVG(d.volume) OVER (
                        ORDER BY d.date
                        ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING
                    ) AS avg_20d_vol
                FROM daily_prices d
                JOIN stocks s ON s.id = d.stock_id
                WHERE s.symbol = '{symbol.upper()}'
                  AND d.date >= CURRENT_DATE - INTERVAL '{months} months'
            )
            SELECT date, close, volume, ROUND(avg_20d_vol) AS avg_20d_vol,
                   ROUND(volume::numeric / NULLIF(avg_20d_vol, 0), 2) AS vol_ratio
            FROM vol_avg
            WHERE avg_20d_vol IS NOT NULL
              AND volume > avg_20d_vol * {multiplier}
            ORDER BY date DESC
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_price_performance(symbols: str, months: int = 12) -> str:
        """
        Compare price performance (returns) across multiple stocks.
        symbols: comma-separated NSE symbols, e.g. "TCS,INFY,WIPRO"
        Returns absolute and percentage returns from the start date.

        Example: get_price_performance("TCS,INFY,WIPRO", 6)
        """
        symbol_list = ", ".join(f"'{s.strip().upper()}'" for s in symbols.split(","))
        sql = f"""
            WITH first_last AS (
                SELECT
                    s.symbol,
                    FIRST_VALUE(d.close) OVER (PARTITION BY s.id ORDER BY d.date ASC) AS start_price,
                    LAST_VALUE(d.close) OVER (PARTITION BY s.id ORDER BY d.date ASC
                        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS end_price,
                    MIN(d.date) OVER (PARTITION BY s.id) AS start_date,
                    MAX(d.date) OVER (PARTITION BY s.id) AS end_date
                FROM daily_prices d
                JOIN stocks s ON s.id = d.stock_id
                WHERE s.symbol IN ({symbol_list})
                  AND d.date >= CURRENT_DATE - INTERVAL '{months} months'
            )
            SELECT DISTINCT symbol, start_date, end_date,
                   ROUND(start_price, 2) AS start_price,
                   ROUND(end_price, 2) AS end_price,
                   ROUND(end_price - start_price, 2) AS abs_return,
                   ROUND(((end_price - start_price) / NULLIF(start_price, 0)) * 100, 2) AS pct_return
            FROM first_last
            ORDER BY pct_return DESC
        """
        return execute_readonly_sql(sql)
