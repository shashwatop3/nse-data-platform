package com.bloomberglite.stockdataservice.stock_data_service.entity;

import jakarta.persistence.*;
import lombok.Data;

import java.time.OffsetDateTime;

@Data
@Entity
@Table(name = "ingestion_log")
public class IngestionLog {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)  // BIGSERIAL — DB auto-increments
    private Long id;

    @Column(name = "job_name", nullable = false)
    private String jobName;

    @Column(name = "status", nullable = false)
    private String status;      // SUCCESS, FAILED, SKIPPED

    @Column(name = "records_fetched")
    private Integer recordsFetched;

    @Column(name = "records_inserted")
    private Integer recordsInserted;

    @Column(name = "error_message")
    private String errorMessage;

    @Column(name = "started_at", nullable = false)
    private OffsetDateTime startedAt;

    @Column(name = "completed_at")
    private OffsetDateTime completedAt;
}
