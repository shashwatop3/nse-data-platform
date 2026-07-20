package com.bloomberglite.stockdataservice.stock_data_service.controller;


import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import com.bloomberglite.stockdataservice.stock_data_service.service.StockService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Optional;

@RestController
@RequestMapping("/api/stocks")
public class StockController {

    private final StockService stockService;
    @Autowired
    public StockController(StockService stockService) {
        this.stockService = stockService;
    }

    @GetMapping
    public List<Stock> findAll() {
        return stockService.getAllStocks();
    }

    @GetMapping("/symbol/{symbol}")
    public Stock findStockBySymbol(@PathVariable("symbol") String symbol) {
        return stockService.getStockBySymbol(symbol);
    }

    @GetMapping("/isin/{isin}")
    public Optional<Stock> findStockByIsin(@PathVariable("isin") String isin) {
        return stockService.getStockByIsin(isin);
    }


}
