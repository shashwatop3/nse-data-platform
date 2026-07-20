package com.bloomberglite.stockdataservice.stock_data_service.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import lombok.Data;

import java.io.Serializable;
import java.time.LocalDate;

// Composite PK for quarterly_results: (stock_id, period_end_date, period_type, report_type)
@Data
@Embeddable
public class QuarterlyResultId implements Serializable {

    @Column(name = "stock_id")
    private Integer stockId;

    private LocalDate periodEndDate;
    private String periodType;      // e.g. "Q1", "Q2", "Annual"
    private String reportType;      // e.g. "Standalone", "Consolidated"
}
