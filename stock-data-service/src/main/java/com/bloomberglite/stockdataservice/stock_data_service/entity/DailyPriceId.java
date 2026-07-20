package com.bloomberglite.stockdataservice.stock_data_service.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import lombok.Data;

import java.io.Serializable;
import java.time.LocalDate;

// Composite primary key class for DailyPrice (stock_id + date)
// Must implement Serializable — JPA requirement for all ID classes
@Data
@Embeddable
public class DailyPriceId implements Serializable {

    @Column(name = "stock_id")
    private Integer stockId;

    private LocalDate date;
}
