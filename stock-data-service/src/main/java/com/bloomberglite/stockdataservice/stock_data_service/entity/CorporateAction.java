package com.bloomberglite.stockdataservice.stock_data_service.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonUnwrapped;
import jakarta.persistence.*;
import lombok.Data;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.Map;

@Data
@Entity
@Table(name = "corporate_actions")
public class CorporateAction {

    @EmbeddedId
    @JsonUnwrapped
    private CorporateActionId id;  // unwraps isin, actionType, exDate to top-level JSON fields

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY)
    @MapsId("stockId")
    @JoinColumn(name = "stock_id")
    private Stock stock;

    @Column(name = "record_date")
    private LocalDate recordDate;

    // JSONB column — stored as a flexible key-value map
    // e.g. { "dividend_amount": 5.0, "ratio": "1:2" }
    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "details", columnDefinition = "jsonb")
    private Map<String, Object> details;

    @Column(name = "created_at")
    private OffsetDateTime createdAt;
}
