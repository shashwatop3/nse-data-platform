package com.bloomberglite.stockdataservice.stock_data_service.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import lombok.Data;

import java.io.Serializable;
import java.time.LocalDate;

// Composite PK for corporate_actions: (stock_id, action_type, ex_date)
@Data
@Embeddable
public class CorporateActionId implements Serializable {

    @Column(name = "stock_id")
    private Integer stockId;

    private String actionType;  // DIVIDEND, SPLIT, BONUS, RIGHTS
    private LocalDate exDate;
}
