package com.bloomberglite.stockdataservice.stock_data_service.controller;

import com.bloomberglite.stockdataservice.stock_data_service.dao.IngestionLogDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dto.LatestPriceResponse;
import com.bloomberglite.stockdataservice.stock_data_service.entity.DailyPrice;
import com.bloomberglite.stockdataservice.stock_data_service.entity.IngestionLog;
import com.bloomberglite.stockdataservice.stock_data_service.ingestion.DailyPriceIngestionJob;
import com.bloomberglite.stockdataservice.stock_data_service.service.DailyPriceService;
import com.bloomberglite.stockdataservice.stock_data_service.service.StockService;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.data.web.PageableDefault;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/prices")
@RequiredArgsConstructor
public class DailyPriceController {

    private final DailyPriceService dailyPriceService;
    private final DailyPriceIngestionJob dailyPriceIngestionJob;
    private final IngestionLogDAO ingestionLogDAO;
    private final StockService stockService;

    // GET /api/prices/{isin}?from=2024-01-01&to=2024-03-31
    @GetMapping("/{isin}")
    public Page<DailyPrice> getPrices(
            @PathVariable String isin,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to,
            @PageableDefault(size = 365, sort = "id.date", direction = Sort.Direction.DESC) Pageable pageable) {
        LocalDate resolvedTo = to != null ? to : LocalDate.now();
        LocalDate resolvedFrom = from != null ? from : LocalDate.of(2000, 1, 1);
        return dailyPriceService.getPricesByDateRange(isin, resolvedFrom, resolvedTo, pageable);
    }

    // GET /api/prices/{isin}/latest
    @GetMapping("/{isin}/latest")
    public ResponseEntity<LatestPriceResponse> getLatestPrice(@PathVariable String isin) {
        return dailyPriceService.getLatestPrice(isin)
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

    // POST /api/prices/ingest?date=2026-04-08  — manual trigger for testing
    @PostMapping("/ingest")
    public ResponseEntity<String> triggerIngestion(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        LocalDate targetDate = (date != null) ? date : LocalDate.now();
        dailyPriceIngestionJob.run(targetDate);
        return ResponseEntity.ok("Ingestion triggered for " + targetDate);
    }

    // GET /api/prices/by-symbol/{symbol}?from=2024-01-01&to=2024-03-31
    @GetMapping("/by-symbol/{symbol}")
    public Page<DailyPrice> getPricesBySymbol(
            @PathVariable String symbol,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to,
            @PageableDefault(size = 365, sort = "id.date", direction = Sort.Direction.DESC) Pageable pageable) {
        LocalDate resolvedTo = to != null ? to : LocalDate.now();
        LocalDate resolvedFrom = from != null ? from : LocalDate.of(2000, 1, 1);
        return dailyPriceService.getPricesByDateRange(stockService.resolveIsin(symbol), resolvedFrom, resolvedTo, pageable);
    }

    // GET /api/prices/by-symbol/{symbol}/latest
    @GetMapping("/by-symbol/{symbol}/latest")
    public ResponseEntity<LatestPriceResponse> getLatestPriceBySymbol(@PathVariable String symbol) {
        try {
            return dailyPriceService.getLatestPrice(stockService.resolveIsin(symbol))
                    .map(ResponseEntity::ok)
                    .orElse(ResponseEntity.notFound().build());
        } catch (RuntimeException e) {
            return ResponseEntity.notFound().build();
        }
    }

    @GetMapping("/ingest/status")
    public ResponseEntity<IngestionLog> ingestionStatus() {
        return ingestionLogDAO.findTopByJobNameOrderByStartedAtDesc("DAILY_PRICE_INGESTION")
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

}
