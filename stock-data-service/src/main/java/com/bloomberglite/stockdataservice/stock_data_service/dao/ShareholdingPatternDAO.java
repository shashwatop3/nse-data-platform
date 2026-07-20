package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.ShareholdingPattern;
import com.bloomberglite.stockdataservice.stock_data_service.entity.ShareholdingPatternId;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ShareholdingPatternDAO extends JpaRepository<ShareholdingPattern, ShareholdingPatternId> {
    List<ShareholdingPattern> findByIdStockIdOrderByIdPeriodDesc(Integer stockId);
}
