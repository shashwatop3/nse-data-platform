package com.bloomberglite.stockdataservice.stock_data_service.controller;

import com.bloomberglite.stockdataservice.stock_data_service.dao.ShareholdingPatternDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dao.StockDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dao.StockPeerDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dao.StockSpecification;
import com.bloomberglite.stockdataservice.stock_data_service.dto.ScreenerFilter;
import com.bloomberglite.stockdataservice.stock_data_service.entity.ShareholdingPattern;
import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import com.bloomberglite.stockdataservice.stock_data_service.entity.StockPeer;
import com.bloomberglite.stockdataservice.stock_data_service.ingestion.ScreenerIngestionJob;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/screener")
@RequiredArgsConstructor
public class ScreenerController {

    private final ScreenerIngestionJob screenerIngestionJob;
    private final StockDAO stockDAO;
    private final StockPeerDAO stockPeerDAO;
    private final ShareholdingPatternDAO shareholdingPatternDAO;

    /**
     * Filter stocks with dynamic criteria, sorting, and pagination.
     * GET /api/screener/filter?minRoe=15&maxPe=25&sector=IT&sortBy=marketCap&order=desc&page=0&size=50
     */
    @GetMapping("/filter")
    public Page<Stock> filterStocks(@ModelAttribute ScreenerFilter filter) {
        Sort sort = filter.getOrder().equalsIgnoreCase("asc")
                ? Sort.by(filter.getSortBy()).ascending()
                : Sort.by(filter.getSortBy()).descending();
        PageRequest pageable = PageRequest.of(filter.getPage(), filter.getSize(), sort);
        return stockDAO.findAll(StockSpecification.fromFilter(filter), pageable);
    }

    /**
     * Trigger full screener.in data ingestion for a symbol.
     * POST /api/screener/ingest/RELIANCE
     */
    @PostMapping("/ingest/{symbol}")
    public ResponseEntity<Map<String, Object>> ingest(@PathVariable String symbol) {
        Map<String, Object> result = screenerIngestionJob.run(symbol);
        boolean failed = "FAILED".equals(result.get("status"));
        return failed
                ? ResponseEntity.status(500).body(result)
                : ResponseEntity.ok(result);
    }

    /**
     * Get stock overview (all screener fields).
     * GET /api/screener/overview/RELIANCE
     */
    @GetMapping("/overview/{symbol}")
    public ResponseEntity<Stock> getOverview(@PathVariable String symbol) {
        return stockDAO.findStockBySymbol(symbol.toUpperCase())
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }

    /**
     * Get peers for a symbol.
     * GET /api/screener/peers/RELIANCE
     */
    @GetMapping("/peers/{symbol}")
    public ResponseEntity<List<StockPeer>> getPeers(@PathVariable String symbol) {
        return stockDAO.findStockBySymbol(symbol.toUpperCase())
                .map(stock -> {
                    List<StockPeer> peers = stockPeerDAO.findByStockId(stock.getId());
                    return ResponseEntity.ok(peers);
                })
                .orElse(ResponseEntity.notFound().build());
    }

    /**
     * Get shareholding pattern for a symbol.
     * GET /api/screener/shareholding/RELIANCE
     */
    @GetMapping("/shareholding/{symbol}")
    public ResponseEntity<List<ShareholdingPattern>> getShareholding(@PathVariable String symbol) {
        return stockDAO.findStockBySymbol(symbol.toUpperCase())
                .map(stock -> {
                    List<ShareholdingPattern> patterns =
                            shareholdingPatternDAO.findByIdStockIdOrderByIdPeriodDesc(stock.getId());
                    return ResponseEntity.ok(patterns);
                })
                .orElse(ResponseEntity.notFound().build());
    }
}
