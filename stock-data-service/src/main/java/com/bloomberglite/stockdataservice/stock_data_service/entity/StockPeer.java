package com.bloomberglite.stockdataservice.stock_data_service.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.*;
import lombok.Data;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

@Data
@Entity
@Table(name = "stock_peers")
public class StockPeer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    // The stock this peer list belongs to
    @Column(name = "stock_id", nullable = false)
    private Integer stockId;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "stock_id", insertable = false, updatable = false)
    private Stock stock;

    // Peer company info (the peer itself)
    @Column(name = "peer_name")
    private String peerName;

    @Column(name = "peer_symbol")
    private String peerSymbol;

    // Screener peer table columns
    @Column(name = "cmp")
    private BigDecimal cmp;             // Current Market Price

    @Column(name = "pe")
    private BigDecimal pe;              // P/E Ratio

    @Column(name = "market_cap")
    private BigDecimal marketCap;

    @Column(name = "div_yield")
    private BigDecimal divYield;        // Dividend Yield %

    @Column(name = "np_qtr")
    private BigDecimal npQtr;           // Net Profit (latest quarter, Cr)

    @Column(name = "qtr_profit_var")
    private BigDecimal qtrProfitVar;    // Quarterly profit variation %

    @Column(name = "sales_qtr")
    private BigDecimal salesQtr;        // Sales latest quarter (Cr)

    @Column(name = "qtr_sales_var")
    private BigDecimal qtrSalesVar;     // Quarterly sales variation %

    @Column(name = "roce")
    private BigDecimal roce;            // ROCE %

    @Column(name = "updated_at")
    private OffsetDateTime updatedAt;
}