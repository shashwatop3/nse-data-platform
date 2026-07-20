package com.bloomberglite.stockdataservice.stock_data_service.service;

import com.bloomberglite.stockdataservice.stock_data_service.dao.StockDAO;
import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Optional;

@Service
@RequiredArgsConstructor    // Lombok: generates constructor for all `final` fields (replaces @Autowired)
public class StockService {

    private final StockDAO stockDAO;    // final + @RequiredArgsConstructor = constructor injection

    public List<Stock> getAllStocks() {
        return stockDAO.findAll();
    }

    public Stock getStockBySymbol(String symbol) {
        return stockDAO.findStockBySymbol(symbol).orElse(null);
    }

    public Optional<Stock> getStockByIsin(String isin) {
        return stockDAO.findByIsin(isin);
    }

    // Resolve symbol → stock; throws if not found
    public Stock resolveStock(String symbol) {
        return stockDAO.findStockBySymbol(symbol)
                .orElseThrow(() -> new RuntimeException("Stock not found for symbol: " + symbol));
    }

    // Resolve isin → stock; throws if not found
    public Stock resolveStockByIsin(String isin) {
        return stockDAO.findByIsin(isin)
                .orElseThrow(() -> new RuntimeException("Stock not found for ISIN: " + isin));
    }

    // Resolve symbol → ISIN; throws if not found
    public String resolveIsin(String symbol) {
        return resolveStock(symbol).getIsin();
    }
}
