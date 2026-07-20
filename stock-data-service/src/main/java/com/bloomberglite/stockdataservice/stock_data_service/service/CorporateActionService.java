package com.bloomberglite.stockdataservice.stock_data_service.service;

import com.bloomberglite.stockdataservice.stock_data_service.dao.CorporateActionDAO;
import com.bloomberglite.stockdataservice.stock_data_service.entity.CorporateAction;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class CorporateActionService {

    private final CorporateActionDAO corporateActionDAO;
    private final StockService stockService;

    public List<CorporateAction> getAllActions(String isin) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return corporateActionDAO.findByIdStockIdOrderByIdExDateDesc(stockId);
    }

    public List<CorporateAction> getActionsByType(String isin, String actionType) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return corporateActionDAO.findByIdStockIdAndIdActionTypeOrderByIdExDateDesc(stockId, actionType);
    }
}
