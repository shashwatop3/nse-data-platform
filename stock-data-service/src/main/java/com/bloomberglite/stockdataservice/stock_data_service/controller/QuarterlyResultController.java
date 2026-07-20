package com.bloomberglite.stockdataservice.stock_data_service.controller;

import com.bloomberglite.stockdataservice.stock_data_service.entity.QuarterlyResult;
import com.bloomberglite.stockdataservice.stock_data_service.service.QuarterlyResultService;
import com.bloomberglite.stockdataservice.stock_data_service.service.StockService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/financials")
@RequiredArgsConstructor
public class QuarterlyResultController {

    private final QuarterlyResultService quarterlyResultService;
    private final StockService stockService;

    // GET /api/financials/{isin}
    @GetMapping("/{isin}")
    public List<QuarterlyResult> getAllResults(@PathVariable String isin) {
        return quarterlyResultService.getAllResults(isin);
    }

    // GET /api/financials/{isin}/filter?reportType=Standalone
    @GetMapping("/{isin}/filter")
    public List<QuarterlyResult> getByReportType(
            @PathVariable String isin,
            @RequestParam String reportType) {
        return quarterlyResultService.getResultsByReportType(isin, reportType);
    }

    // GET /api/financials/by-symbol/{symbol}
    @GetMapping("/by-symbol/{symbol}")
    public List<QuarterlyResult> getAllResultsBySymbol(@PathVariable String symbol) {
        return quarterlyResultService.getAllResults(stockService.resolveIsin(symbol));
    }

    // GET /api/financials/by-symbol/{symbol}/filter?reportType=Standalone
    @GetMapping("/by-symbol/{symbol}/filter")
    public List<QuarterlyResult> getByReportTypeBySymbol(
            @PathVariable String symbol,
            @RequestParam String reportType) {
        return quarterlyResultService.getResultsByReportType(stockService.resolveIsin(symbol), reportType);
    }
}
