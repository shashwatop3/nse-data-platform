package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.StockPeer;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface StockPeerDAO extends JpaRepository<StockPeer, Long> {
    List<StockPeer> findByStockId(Integer stockId);
    void deleteByStockId(Integer stockId);
}
