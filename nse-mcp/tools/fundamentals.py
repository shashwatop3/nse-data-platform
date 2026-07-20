from db import execute_readonly_sql


def register(mcp):

    @mcp.tool()
    def get_quarterly_results(symbol: str, periods: int = 8) -> str:
        """
        Get quarterly P&L results for a stock: sales, expenses, operating profit, OPM%, net profit, EPS.
        periods: number of quarters to fetch (default 8 = 2 years).

        Example: get_quarterly_results("TCS", 12)
        """
        sql = f"""
            SELECT q.period_end_date, q.period_type, q.report_type,
                   q.sales, q.expenses, q.operating_profit,
                   q.opm, q.other_income, q.net_profit, q.eps,
                   q.tax_percent
            FROM quarterly_results q
            JOIN stocks s ON s.id = q.stock_id
            WHERE s.symbol = '{symbol.upper()}'
              AND q.period_type = 'quarterly'
            ORDER BY q.period_end_date DESC
            LIMIT {periods}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_annual_results(symbol: str, years: int = 5) -> str:
        """
        Get annual P&L results for a stock.
        years: number of financial years to fetch (default 5).

        Example: get_annual_results("RELIANCE", 5)
        """
        sql = f"""
            SELECT q.period_end_date, q.sales, q.expenses, q.operating_profit,
                   q.opm, q.net_profit, q.eps, q.equity_capital, q.borrowings,
                   q.total_liabilities, q.investments, q.net_cash_flow,
                   q.debtor_days, q.inventory_days, q.cash_conversion_cycle,
                   q.roce
            FROM quarterly_results q
            JOIN stocks s ON s.id = q.stock_id
            WHERE s.symbol = '{symbol.upper()}'
              AND q.period_type = 'annual'
            ORDER BY q.period_end_date DESC
            LIMIT {years}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_stock_overview(symbol: str) -> str:
        """
        Get key fundamental data for a stock from the stocks table:
        market cap, current price, 52-week high/low, P/E, ROE, ROCE, book value, etc.

        Example: get_stock_overview("HDFC")
        """
        sql = f"""
            SELECT s.symbol, s.company_name, s.sector, s.industry,
                   s.market_cap, s.current_price,
                   s.high_52w, s.low_52w, s.stock_pe,
                   s.book_value, s.dividend_yield,
                   s.roe, s.roce, s.face_value,
                   s.nse_code, s.bse_code, s.isin,
                   s.is_active, s.about
            FROM stocks s
            WHERE s.symbol = '{symbol.upper()}'
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_revenue_growth_trend(symbol: str, periods: int = 8) -> str:
        """
        Calculate quarter-over-quarter and year-over-year revenue growth for a stock.

        Example: get_revenue_growth_trend("INFY", 8)
        """
        sql = f"""
            WITH q AS (
                SELECT q.period_end_date, q.sales, q.net_profit, q.opm,
                       LAG(q.sales, 1) OVER (ORDER BY q.period_end_date) AS prev_qtr_sales,
                       LAG(q.sales, 4) OVER (ORDER BY q.period_end_date) AS prev_yr_sales,
                       LAG(q.net_profit, 4) OVER (ORDER BY q.period_end_date) AS prev_yr_profit
                FROM quarterly_results q
                JOIN stocks s ON s.id = q.stock_id
                WHERE s.symbol = '{symbol.upper()}'
                  AND q.period_type = 'quarterly'
                ORDER BY q.period_end_date DESC
                LIMIT {periods + 4}
            )
            SELECT period_end_date, sales, net_profit, opm,
                   ROUND(((sales - prev_qtr_sales)::numeric / NULLIF(prev_qtr_sales, 0)) * 100, 1) AS qoq_sales_growth,
                   ROUND(((sales - prev_yr_sales)::numeric / NULLIF(prev_yr_sales, 0)) * 100, 1) AS yoy_sales_growth,
                   ROUND(((net_profit - prev_yr_profit)::numeric / NULLIF(prev_yr_profit, 0)) * 100, 1) AS yoy_profit_growth
            FROM q
            ORDER BY period_end_date DESC
            LIMIT {periods}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_shareholding_pattern(symbol: str, periods: int = 4) -> str:
        """
        Get shareholding pattern history (promoters, FII, DII, public) for a stock.

        Example: get_shareholding_pattern("TCS", 6)
        """
        sql = f"""
            SELECT sp.period, sp.promoters, sp.fii, sp.dii, sp.public_holding,
                   sp.others, sp.no_of_shareholders
            FROM shareholding_patterns sp
            JOIN stocks s ON s.id = sp.stock_id
            WHERE s.symbol = '{symbol.upper()}'
            ORDER BY sp.period DESC
            LIMIT {periods}
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_corporate_actions(symbol: str, years: int = 3) -> str:
        """
        Get corporate actions (dividends, bonuses, splits, rights) for a stock.

        Example: get_corporate_actions("INFY", 5)
        """
        sql = f"""
            SELECT ca.action_type, ca.ex_date, ca.record_date, ca.details
            FROM corporate_actions ca
            JOIN stocks s ON s.id = ca.stock_id
            WHERE s.symbol = '{symbol.upper()}'
              AND ca.ex_date >= CURRENT_DATE - INTERVAL '{years} years'
            ORDER BY ca.ex_date DESC
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def get_peer_comparison(symbol: str) -> str:
        """
        Get peer comparison data for a stock (competitors in same sector).

        Example: get_peer_comparison("TCS")
        """
        sql = f"""
            SELECT sp.peer_name, sp.peer_symbol, sp.cmp, sp.pe,
                   ROUND(sp.market_cap, 2) AS market_cap_cr
            FROM stock_peers sp
            JOIN stocks s ON s.id = sp.stock_id
            WHERE s.symbol = '{symbol.upper()}'
            ORDER BY sp.market_cap DESC NULLS LAST
        """
        return execute_readonly_sql(sql)

    @mcp.tool()
    def compare_quarterly_results(symbols: str, periods: int = 4) -> str:
        """
        Compare quarterly results across multiple stocks side by side.
        symbols: comma-separated NSE symbols, e.g. "TCS,INFY,WIPRO"

        Example: compare_quarterly_results("TCS,INFY,WIPRO", 4)
        """
        symbol_list = ", ".join(f"'{s.strip().upper()}'" for s in symbols.split(","))
        sql = f"""
            SELECT s.symbol, q.period_end_date, q.sales, q.net_profit,
                   q.opm, q.eps, q.roce
            FROM quarterly_results q
            JOIN stocks s ON s.id = q.stock_id
            WHERE s.symbol IN ({symbol_list})
              AND q.period_type = 'quarterly'
              AND q.period_end_date >= CURRENT_DATE - INTERVAL '{periods * 4} months'
            ORDER BY q.period_end_date DESC, s.symbol
        """
        return execute_readonly_sql(sql)
