package com.bloomberglite.stockdataservice.stock_data_service.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.persistence.*;
import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

@Data                       // Lombok: generates getters, setters, toString, equals, hashCode
@Entity                     // Marks this as a JPA entity (mapped to a DB table)
@Table(name = "stocks")     // Maps to the "stocks" table
public class Stock {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "id")
    private Integer id;

    @Column(name = "isin", unique = true, nullable = false, length = 12)
    private String isin;

    @Column(name = "symbol", nullable = false)
    private String symbol;

    @Column(name = "company_name", nullable = false)
    private String companyName;

    @Column(name = "sector")
    private String sector;

    @Column(name = "industry")
    private String industry;

    @Column(name = "listing_date")
    private LocalDate listingDate;

    @JsonProperty("isFnO")
    @Column(name = "is_fno")
    private boolean isFno;

    @JsonProperty("isActive")
    @Column(name = "is_active")
    private boolean isActive;

    // Screener overview fields
    @Column(name = "bse_code")
    private String bseCode;

    @Column(name = "nse_code")
    private String nseCode;

    @Column(name = "screener_slug")
    private String screenerSlug;

    @Column(name = "market_cap")
    private BigDecimal marketCap;

    @Column(name = "current_price")
    private BigDecimal currentPrice;

    @Column(name = "high_52w")
    private BigDecimal high52w;

    @Column(name = "low_52w")
    private BigDecimal low52w;

    @Column(name = "stock_pe")
    private BigDecimal stockPe;

    @Column(name = "book_value")
    private BigDecimal bookValue;

    @Column(name = "dividend_yield")
    private BigDecimal dividendYield;

    @Column(name = "roce")
    private BigDecimal roce;

    @Column(name = "roe")
    private BigDecimal roe;

    @Column(name = "face_value")
    private BigDecimal faceValue;

    @Column(name = "about", columnDefinition = "TEXT")
    private String about;

    @Column(name = "website")
    private String website;

    @Column(name = "screener_id")
    private Integer screenerId;

    @Column(name = "created_at")
    private OffsetDateTime createdAt;

    @Column(name = "updated_at")
    private OffsetDateTime updatedAt;

    @JsonIgnore
    @OneToMany(mappedBy = "stock", fetch = FetchType.LAZY)
    private List<DailyPrice> dailyPrices;

    @JsonIgnore
    @OneToMany(mappedBy = "stock", fetch = FetchType.LAZY)
    private List<CorporateAction> corporateActions;
}
