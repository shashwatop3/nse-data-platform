package com.bloomberglite.stockdataservice.stock_data_service.service;

import com.bloomberglite.stockdataservice.stock_data_service.dao.QuarterlyResultDAO;
import com.bloomberglite.stockdataservice.stock_data_service.entity.QuarterlyResult;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class QuarterlyResultService {

    private final QuarterlyResultDAO quarterlyResultDAO;
    private final StockService stockService;

    public List<QuarterlyResult> getAllResults(String isin) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return quarterlyResultDAO.findByIdStockIdOrderByIdPeriodEndDateDesc(stockId);
    }

    public List<QuarterlyResult> getResultsByReportType(String isin, String reportType) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return quarterlyResultDAO.findByIdStockIdAndIdReportTypeOrderByIdPeriodEndDateDesc(stockId, reportType);
    }
}
