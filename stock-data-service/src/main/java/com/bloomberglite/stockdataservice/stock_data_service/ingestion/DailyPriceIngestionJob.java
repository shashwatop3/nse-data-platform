package com.bloomberglite.stockdataservice.stock_data_service.ingestion;

import com.bloomberglite.stockdataservice.stock_data_service.dao.IngestionLogDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dao.StockDAO;
import com.bloomberglite.stockdataservice.stock_data_service.entity.IngestionLog;
import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.reactive.function.client.WebClient;

import java.io.ByteArrayInputStream;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigDecimal;
import java.sql.Date;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import java.util.zip.ZipInputStream;

@Slf4j
@Component
@RequiredArgsConstructor
public class DailyPriceIngestionJob {

    private static final String JOB_NAME = "DAILY_PRICE_INGESTION";

    private final StockDAO stockDAO;
    private final IngestionLogDAO ingestionLogDAO;
    private final WebClient webClient;
    private final JdbcTemplate jdbcTemplate;

    @Transactional
    public void run(LocalDate date) {
        IngestionLog entry = new IngestionLog();
        entry.setJobName(JOB_NAME);
        entry.setStartedAt(OffsetDateTime.now());
        entry.setStatus("RUNNING");
        ingestionLogDAO.save(entry);

        try {
            String dateStr = date.format(DateTimeFormatter.ofPattern("yyyyMMdd"));
            String url = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_" + dateStr + "_F_0000.csv.zip";

            log.info("Fetching Bhav Copy for {} from NSE...", date);

            byte[] zipBytes = webClient.get()
                    .uri(url)
                    .header("Referer", "https://www.nseindia.com")
                    .retrieve()
                    .bodyToMono(byte[].class)
                    .block();

            if (zipBytes == null || zipBytes.length == 0) {
                markSkipped(entry, "Empty response from NSE — likely a holiday");
                return;
            }

            // Parse CSV from ZIP
            List<String[]> rows = parseCsvFromZip(zipBytes);
            log.info("Fetched {} rows from Bhav Copy", rows.size());
            entry.setRecordsFetched(rows.size());

            // Load ISIN → stock_id map from DB to filter FK violations and get integer key
            Map<String, Integer> isinToStockId = stockDAO.findAll()
                    .stream()
                    .collect(Collectors.toMap(Stock::getIsin, Stock::getId));

            // Map rows to batch args for native upsert
            String upsertSql = """
                    INSERT INTO daily_prices (stock_id, date, open, high, low, close, volume)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (stock_id, date) DO UPDATE SET
                        open   = EXCLUDED.open,
                        high   = EXCLUDED.high,
                        low    = EXCLUDED.low,
                        close  = EXCLUDED.close,
                        volume = EXCLUDED.volume
                    """;

            List<Object[]> batchArgs = new ArrayList<>();
            for (String[] cols : rows) {
                try {
                    String isin   = cols[6].trim();
                    String series = cols[8].trim();
                    Integer stockId = isinToStockId.get(isin);

                    if (!series.equals("EQ") || stockId == null) continue;

                    batchArgs.add(new Object[]{
                            stockId,
                            Date.valueOf(LocalDate.parse(cols[1].trim())),
                            parseBigDecimal(cols[14]),
                            parseBigDecimal(cols[15]),
                            parseBigDecimal(cols[16]),
                            parseBigDecimal(cols[17]),
                            parseLong(cols[24])
                    });
                } catch (Exception e) {
                    // Skip malformed rows
                }
            }

            jdbcTemplate.batchUpdate(upsertSql, batchArgs);

            markSuccess(entry, rows.size(), batchArgs.size());
            log.info("Inserted/updated {} price rows for {}", batchArgs.size(), date);

        } catch (Exception e) {
            markFailed(entry, e.getMessage());
            log.error("Daily price ingestion failed for {}: {}", date, e.getMessage());
        }
    }

    private List<String[]> parseCsvFromZip(byte[] zipBytes) throws Exception {
        List<String[]> rows = new ArrayList<>();
        try (ZipInputStream zis = new ZipInputStream(new ByteArrayInputStream(zipBytes))) {
            zis.getNextEntry();  // move to first file in zip
            BufferedReader reader = new BufferedReader(new InputStreamReader(zis));
            reader.readLine(); // skip header
            String line;
            while ((line = reader.readLine()) != null) {
                if (!line.isBlank()) rows.add(line.split(","));
            }
        }
        return rows;
    }

    private BigDecimal parseBigDecimal(String val) {
        try { return new BigDecimal(val.trim()); } catch (Exception e) { return null; }
    }

    private Long parseLong(String val) {
        try { return Long.parseLong(val.trim()); } catch (Exception e) { return null; }
    }

    private void markSuccess(IngestionLog entry, int fetched, int inserted) {
        entry.setStatus("SUCCESS");
        entry.setRecordsFetched(fetched);
        entry.setRecordsInserted(inserted);
        entry.setCompletedAt(OffsetDateTime.now());
        ingestionLogDAO.save(entry);
    }

    private void markFailed(IngestionLog entry, String error) {
        entry.setStatus("FAILED");
        entry.setErrorMessage(error);
        entry.setCompletedAt(OffsetDateTime.now());
        ingestionLogDAO.save(entry);
    }

    private void markSkipped(IngestionLog entry, String reason) {
        entry.setStatus("SKIPPED");
        entry.setErrorMessage(reason);
        entry.setCompletedAt(OffsetDateTime.now());
        ingestionLogDAO.save(entry);
    }
}
