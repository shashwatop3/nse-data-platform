package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.CorporateAction;
import com.bloomberglite.stockdataservice.stock_data_service.entity.CorporateActionId;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface CorporateActionDAO extends JpaRepository<CorporateAction, CorporateActionId> {

    // All corporate actions for a stock, most recent first
    List<CorporateAction> findByIdStockIdOrderByIdExDateDesc(Integer stockId);

    // Filter by action type (DIVIDEND, SPLIT, BONUS, RIGHTS), most recent first
    List<CorporateAction> findByIdStockIdAndIdActionTypeOrderByIdExDateDesc(Integer stockId, String actionType);
}
