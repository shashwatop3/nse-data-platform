package com.bloomberglite.stockdataservice.stock_data_service.config;

import com.bloomberglite.stockdataservice.stock_data_service.dao.DailyPriceDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dao.StockDAO;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.time.LocalDate;

@Component
public class StartupLogger {

    private static final Logger log = LoggerFactory.getLogger(StartupLogger.class);

    private final StockDAO stockDAO;
    private final DailyPriceDAO dailyPriceDAO;
    private final JdbcTemplate jdbc;

    @Value("${server.port:8081}")
    private int port;

    public StartupLogger(StockDAO stockDAO, DailyPriceDAO dailyPriceDAO, JdbcTemplate jdbc) {
        this.stockDAO = stockDAO;
        this.dailyPriceDAO = dailyPriceDAO;
        this.jdbc = jdbc;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void onReady() {
        try {
            long totalStocks  = stockDAO.count();
            long activeStocks = stockDAO.countByIsActiveTrue();

            LocalDate lastDate = jdbc.queryForObject(
                "SELECT MAX(date) FROM daily_prices", LocalDate.class);

            long priceRows = jdbc.queryForObject(
                "SELECT COUNT(*) FROM daily_prices WHERE date = ?", Long.class, lastDate);

            long quarterlyRows = jdbc.queryForObject(
                "SELECT COUNT(*) FROM quarterly_results", Long.class);

            log.info("""

                ╔══════════════════════════════════════════════════╗
                ║           Bloomberg Lite  —  READY               ║
                ╠══════════════════════════════════════════════════╣
                ║  URL          :  http://localhost:{}            ║
                ║  API          :  http://localhost:{}/api        ║
                ╠══════════════════════════════════════════════════╣
                ║  Stocks       :  {} total  /  {} active         ║
                ║  Prices       :  last date {}  ({} rows)       ║
                ║  Financials   :  {} quarterly result rows       ║
                ╚══════════════════════════════════════════════════╝
                """,
                port, port,
                totalStocks, activeStocks,
                lastDate, priceRows,
                quarterlyRows
            );

        } catch (Exception e) {
            log.warn("Startup summary unavailable: {}", e.getMessage());
        }
    }
}
