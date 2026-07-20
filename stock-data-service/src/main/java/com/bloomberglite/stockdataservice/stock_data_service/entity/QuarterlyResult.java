package com.bloomberglite.stockdataservice.stock_data_service.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import jakarta.persistence.*;
import lombok.Data;

import java.math.BigDecimal;

@Data
@Entity
@Table(name = "quarterly_results")
public class QuarterlyResult {

    @EmbeddedId
    @JsonUnwrapped
    private QuarterlyResultId id;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY)
    @MapsId("stockId")
    @JoinColumn(name = "stock_id")
    private Stock stock;

    // Income Statement (Quarterly / Annual)
    private Long sales;             // Revenue / Sales
    private Long expenses;          // Total Expenses
    private Long operatingProfit;   // EBITDA / Operating Profit
    private BigDecimal opm;         // Operating Profit Margin %
    private Long otherIncome;
    private Long interest;
    private Long depreciation;
    private Long pbt;               // Profit Before Tax
    private BigDecimal taxPercent;  // Tax %
    private Long netProfit;
    private BigDecimal eps;         // Earnings Per Share

    // Balance Sheet (Annual)
    private Long equityCapital;
    private Long reserves;
    private Long borrowings;
    private Long otherLiabilities;
    private Long totalLiabilities;
    private Long fixedAssets;
    private Long cwip;              // Capital Work In Progress
    private Long investments;
    private Long otherAssets;
    private Long totalAssets;

    // Cash Flow (Annual)
    private Long cfo;               // Cash Flow from Operations
    private Long cfi;               // Cash Flow from Investing
    private Long cff;               // Cash Flow from Financing
    private Long netCashFlow;

    // Ratios (Annual)
    private BigDecimal debtorDays;
    private BigDecimal inventoryDays;
    private BigDecimal daysPayable;
    private BigDecimal cashConversionCycle;
    private BigDecimal workingCapitalDays;
    private BigDecimal roce;

    // Computed field for frontend: combines periodType + periodEndDate into a readable label
    // e.g. "Q2 FY2024" or "Annual FY2024"
    @JsonProperty("period")
    @Transient
    public String getPeriod() {
        if (id == null || id.getPeriodEndDate() == null) return null;
        int year = id.getPeriodEndDate().getYear();
        // Indian FY: April–March, so FY year is +1 if month >= 4
        int fyYear = id.getPeriodEndDate().getMonthValue() >= 4 ? year + 1 : year;
        String type = id.getPeriodType() != null ? id.getPeriodType() : "";
        return type + " FY" + fyYear;
    }
}
