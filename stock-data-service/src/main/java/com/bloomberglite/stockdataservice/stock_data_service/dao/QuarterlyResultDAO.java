package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.QuarterlyResult;
import com.bloomberglite.stockdataservice.stock_data_service.entity.QuarterlyResultId;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface QuarterlyResultDAO extends JpaRepository<QuarterlyResult, QuarterlyResultId> {

    // All results for a stock, most recent first
    List<QuarterlyResult> findByIdStockIdOrderByIdPeriodEndDateDesc(Integer stockId);

    // Filter by report type (Standalone / Consolidated), most recent first
    List<QuarterlyResult> findByIdStockIdAndIdReportTypeOrderByIdPeriodEndDateDesc(Integer stockId, String reportType);
}
