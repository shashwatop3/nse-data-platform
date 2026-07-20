package com.bloomberglite.stockdataservice.stock_data_service.dto;

import lombok.Data;
import java.math.BigDecimal;

@Data
public class ScreenerFilter {
    // Valuation
    private BigDecimal minPe;
    private BigDecimal maxPe;

    // Profitability
    private BigDecimal minRoe;
    private BigDecimal minRoce;

    // Size
    private BigDecimal minMarketCap;   // in Crores
    private BigDecimal maxMarketCap;

    // Category
    private String sector;
    private Boolean isFno;

    // Sorting
    private String sortBy = "marketCap";   // default sort
    private String order = "desc";         // asc or desc

    // Pagination
    private int page = 0;
    private int size = 50;
}
