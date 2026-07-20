package com.bloomberglite.stockdataservice.stock_data_service.controller;

import com.bloomberglite.stockdataservice.stock_data_service.entity.CorporateAction;
import com.bloomberglite.stockdataservice.stock_data_service.service.CorporateActionService;
import com.bloomberglite.stockdataservice.stock_data_service.service.StockService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/corporate-actions")
@RequiredArgsConstructor
public class CorporateActionController {

    private final CorporateActionService corporateActionService;
    private final StockService stockService;

    // GET /api/corporate-actions/{isin}
    @GetMapping("/{isin}")
    public List<CorporateAction> getAllActions(@PathVariable String isin) {
        return corporateActionService.getAllActions(isin);
    }

    // GET /api/corporate-actions/{isin}/filter?actionType=DIVIDEND
    @GetMapping("/{isin}/filter")
    public List<CorporateAction> getByActionType(
            @PathVariable String isin,
            @RequestParam String actionType) {
        return corporateActionService.getActionsByType(isin, actionType);
    }

    // GET /api/corporate-actions/by-symbol/{symbol}
    @GetMapping("/by-symbol/{symbol}")
    public List<CorporateAction> getAllActionsBySymbol(@PathVariable String symbol) {
        return corporateActionService.getAllActions(stockService.resolveIsin(symbol));
    }

    // GET /api/corporate-actions/by-symbol/{symbol}/filter?actionType=DIVIDEND
    @GetMapping("/by-symbol/{symbol}/filter")
    public List<CorporateAction> getByActionTypeBySymbol(
            @PathVariable String symbol,
            @RequestParam String actionType) {
        return corporateActionService.getActionsByType(stockService.resolveIsin(symbol), actionType);
    }
}
