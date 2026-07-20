package com.bloomberglite.stockdataservice.stock_data_service.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import jakarta.persistence.*;
import lombok.Data;

import java.math.BigDecimal;

@Data
@Entity
@Table(name = "shareholding_patterns")
public class ShareholdingPattern {

    @EmbeddedId
    @JsonUnwrapped
    private ShareholdingPatternId id;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY)
    @MapsId("stockId")
    @JoinColumn(name = "stock_id")
    private Stock stock;

    @Column(name = "promoters")
    private BigDecimal promoters;       // Promoter holding %

    @Column(name = "fii")
    private BigDecimal fii;             // Foreign Institutional Investors %

    @Column(name = "dii")
    private BigDecimal dii;             // Domestic Institutional Investors %

    @Column(name = "public_holding")
    private BigDecimal publicHolding;   // Public %

    @Column(name = "others")
    private BigDecimal others;          // Others %

    @Column(name = "no_of_shareholders")
    private Long noOfShareholders;
}
