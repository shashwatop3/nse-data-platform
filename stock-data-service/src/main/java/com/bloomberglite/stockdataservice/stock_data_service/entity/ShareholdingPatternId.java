package com.bloomberglite.stockdataservice.stock_data_service.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import lombok.Data;

import java.io.Serializable;

// Composite PK: (stock_id, period) — period is "Dec 2024", "Mar 2025" etc.
@Data
@Embeddable
public class ShareholdingPatternId implements Serializable {

    @Column(name = "stock_id")
    private Integer stockId;

    private String period;
}
