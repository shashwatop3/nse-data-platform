package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;

import java.util.Optional;

public interface StockDAO extends JpaRepository<Stock, Integer>, JpaSpecificationExecutor<Stock> {
    Optional<Stock> findStockBySymbol(String symbol);
    Optional<Stock> findByIsin(String isin);
    long countByIsActiveTrue();
}
