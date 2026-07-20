from db import execute_readonly_sql


def register(mcp):

    @mcp.tool()
    def screen_stocks(
        min_roe: float = None,
        max_pe: float = None,
        min_roce: float = None,
        max_debt_equity: float = None,
        sector: str = None,
        min_market_cap_cr: float = None,
        max_market_cap_cr: float = None,
        limit: int = 20,
    ) -> str:
        """
        Screen NSE stocks by fundamental filters. All parameters are optional.
        Returns stocks ranked by ROE descending.

        Parameters:
          min_roe: minimum Return on Equity (%)
          max_pe: maximum Price-to-Earnings ratio
          min_roce: minimum Return on Capital Employed (%)
          max_debt_equity: maximum debt-to-equity ratio
          sector: sector name (partial match, e.g. "IT", "Banking", "Pharma")
          min_market_cap_cr: minimum market cap in crores
          max_market_cap_cr: maximum market cap in crores
          limit: max results to return (default 20)

        Example: screen_stocks(min_roe=20, max_pe=30, sector="IT")
        """
        conditions = ["s.is_active = true", "s.roe IS NOT NULL"]

        if min_roe is not None:
            conditions.append(f"s.roe >= {min_roe}")
        if min_roce is not None:
            conditions.append(f"s.roce >= {min_roce}")
        if max_pe is not None:
            conditions.append(f"s.stock_pe <= {max_pe} AND s.stock_pe > 0")
        if sector:
            conditions.append(f"s.sector ILIKE '%{sector}%'")
        if min_market_cap_cr is not None:
            conditions.append(f"s.market_cap >= {min_market_cap_cr}")
        if max_market_cap_cr is not None:
            conditions.append(f"s.market_cap <= {max_market_cap_cr}")

        where = " AND ".join(conditions)

        # max_debt_equity requires joining quarterly_results
        if max_debt_equity is not None:
            sql = f"""
                WITH latest_qr AS (
                    SELECT DISTINCT ON (stock_id)
                        stock_id,
                        borrowings,
                        equity_capital,
                        CASE WHEN equity_capital > 0 THEN ROUND(borrowings::numeric / equity_capital, 2) END AS debt_equity
                    FROM quarterly_results
                    WHERE period_type = 'annual'
                    ORDER BY stock_id, period_end_date DESC
                )
                SELECT s.symbol, s.company_name, s.sector,
                       ROUND(s.market_cap, 0) AS market_cap_cr,
                       s.current_price, s.stock_pe,
                       s.roe, s.roce, lq.debt_equity,
                       s.high_52w, s.low_52w,
                       ROUND(((s.current_price - s.low_52w) / NULLIF(s.low_52w, 0)) * 100, 1) AS pct_above_52w_low
                FROM stocks s
                JOIN latest_qr lq ON lq.stock_id = s.id
                WHERE {where}
                  AND lq.debt_equity <= {max_debt_equity}
                ORDER BY s.roe DESC NULLS LAST
                LIMIT {limit}
            """
        else:
            sql = f"""
                SELECT s.symbol, s.company_name, s.sector,
                       ROUND(s.market_cap, 0) AS market_cap_cr,
                       s.current_price, s.stock_pe,
                       s.roe, s.roce,
                       s.high_52w, s.low_52w,
                       ROUND(((s.current_price - s.low_52w) / NULLIF(s.low_52w, 0)) * 100, 1) AS pct_above_52w_low
                FROM stocks s
                WHERE {where}
                ORDER BY s.roe DESC NULLS LAST
                LIMIT {limit}
            """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def find_near_52w_low(sector: str = None, pct_threshold: float = 10.0, limit: int = 25) -> str:
        """
        Find active stocks trading near their 52-week low (potential value plays).
        pct_threshold: % above 52w low to consider "near" (default 10%).

        Example: find_near_52w_low("Pharma", 15)
        """
        conditions = [
            "s.is_active = true",
            "s.low_52w > 0",
            "s.current_price > 0",
            f"((s.current_price - s.low_52w) / NULLIF(s.low_52w, 0)) * 100 <= {pct_threshold}",
        ]
        if sector:
            conditions.append(f"s.sector ILIKE '%{sector}%'")

        where = " AND ".join(conditions)
        sql = f"""
            SELECT s.symbol, s.company_name, s.sector,
                   s.current_price, s.low_52w, s.high_52w,
                   ROUND(((s.current_price - s.low_52w) / NULLIF(s.low_52w, 0)) * 100, 1) AS pct_above_52w_low,
                   ROUND(s.market_cap, 0) AS market_cap_cr,
                   s.stock_pe, s.roe
            FROM stocks s
            WHERE {where}
            ORDER BY pct_above_52w_low ASC
            LIMIT {limit}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def find_consistent_profit_growers(min_quarters: int = 4, limit: int = 20) -> str:
        """
        Find stocks with consistent YoY net profit growth for N consecutive quarters.
        min_quarters: number of consecutive quarters of YoY growth required (default 4).

        Example: find_consistent_profit_growers(6)
        """
        sql = f"""
            WITH yoy AS (
                SELECT
                    s.symbol, s.company_name, s.sector,
                    q.period_end_date, q.net_profit,
                    LAG(q.net_profit, 4) OVER (PARTITION BY s.id ORDER BY q.period_end_date) AS prev_yr_profit
                FROM quarterly_results q
                JOIN stocks s ON s.id = q.stock_id
                WHERE q.period_type = 'quarterly'
                  AND q.net_profit IS NOT NULL
            ),
            growth_flag AS (
                SELECT symbol, name, sector, period_end_date,
                       CASE WHEN net_profit > COALESCE(prev_yr_profit, 0) AND prev_yr_profit IS NOT NULL THEN 1 ELSE 0 END AS grew
                FROM yoy
            ),
            consecutive AS (
                SELECT symbol, name, sector,
                       SUM(grew) OVER (
                           PARTITION BY symbol
                           ORDER BY period_end_date
                           ROWS BETWEEN {min_quarters - 1} PRECEDING AND CURRENT ROW
                       ) AS streak,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY period_end_date DESC) AS rn
                FROM growth_flag
            )
            SELECT DISTINCT c.symbol, c.name, c.sector,
                   s.roe, s.stock_pe, ROUND(s.market_cap, 0) AS market_cap_cr
            FROM consecutive c
            JOIN stocks s ON s.symbol = c.symbol
            WHERE c.rn = 1 AND c.streak = {min_quarters}
              AND s.is_active = true
            ORDER BY s.roe DESC NULLS LAST
            LIMIT {limit}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_sector_overview(sector: str = None) -> str:
        """
        Get a summary of all sectors (or a specific sector): stock count, avg ROE, avg PE, total market cap.
        If sector is provided, lists individual stocks in that sector.

        Example: get_sector_overview()  # all sectors
        Example: get_sector_overview("IT")  # IT sector stocks
        """
        if sector:
            sql = f"""
                SELECT s.symbol, s.company_name,
                       ROUND(s.market_cap, 0) AS market_cap_cr,
                       s.current_price, s.stock_pe,
                       s.roe, s.roce,
                       s.high_52w, s.low_52w
                FROM stocks s
                WHERE s.sector ILIKE '%{sector}%'
                  AND s.is_active = true
                ORDER BY s.market_cap DESC NULLS LAST
                LIMIT 50
            """
        else:
            sql = """
                SELECT s.sector,
                       COUNT(*) AS num_stocks,
                       ROUND(AVG(s.roe), 1) AS avg_roe,
                       ROUND(AVG(s.roce), 1) AS avg_roce,
                       ROUND(AVG(s.stock_pe), 1) AS avg_pe,
                       ROUND(SUM(s.market_cap) / 100000, 1) AS total_mcap_lakh_cr
                FROM stocks s
                WHERE s.is_active = true
                  AND s.sector IS NOT NULL
                GROUP BY s.sector
                ORDER BY total_mcap_lakh_cr DESC NULLS LAST
            """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def find_improving_current_ratio(min_quarters: int = 3, limit: int = 20) -> str:
        """
        Find stocks where the current ratio (equity_capital / borrowings proxy)
        has improved for N consecutive quarters — signals improving financial health.
        Note: Uses (equity_capital / borrowings) as a debt coverage proxy.

        Example: find_improving_current_ratio(3)
        """
        sql = f"""
            WITH ratios AS (
                SELECT
                    s.symbol, s.company_name, s.sector,
                    q.period_end_date,
                    q.equity_capital, q.borrowings,
                    CASE WHEN q.borrowings > 0 THEN ROUND(q.equity_capital::numeric / q.borrowings, 3) END AS coverage_ratio
                FROM quarterly_results q
                JOIN stocks s ON s.id = q.stock_id
                WHERE q.period_type = 'quarterly'
                  AND q.equity_capital IS NOT NULL AND q.borrowings > 0
            ),
            improving AS (
                SELECT symbol, name, sector, period_end_date, coverage_ratio,
                       LAG(coverage_ratio) OVER (PARTITION BY symbol ORDER BY period_end_date) AS prev_ratio,
                       CASE WHEN coverage_ratio > LAG(coverage_ratio) OVER (PARTITION BY symbol ORDER BY period_end_date)
                            THEN 1 ELSE 0 END AS improved
                FROM ratios
            ),
            streak AS (
                SELECT symbol, name, sector, period_end_date, coverage_ratio,
                       SUM(improved) OVER (
                           PARTITION BY symbol ORDER BY period_end_date
                           ROWS BETWEEN {min_quarters - 1} PRECEDING AND CURRENT ROW
                       ) AS streak_count,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY period_end_date DESC) AS rn
                FROM improving
            )
            SELECT DISTINCT k.symbol, k.name, k.sector, k.coverage_ratio AS latest_coverage,
                   s.roe, s.stock_pe, ROUND(s.market_cap, 0) AS market_cap_cr
            FROM streak k
            JOIN stocks s ON s.symbol = k.symbol
            WHERE k.rn = 1 AND k.streak_count = {min_quarters}
              AND s.is_active = true
            ORDER BY s.market_cap DESC NULLS LAST
            LIMIT {limit}
        """
        return execute_readonly_sql(sql)
