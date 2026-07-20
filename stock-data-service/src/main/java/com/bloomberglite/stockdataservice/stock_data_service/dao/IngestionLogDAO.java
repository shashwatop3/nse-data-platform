package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.IngestionLog;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface IngestionLogDAO extends JpaRepository<IngestionLog, Long> {

    // Last run for a specific job
    Optional<IngestionLog> findTopByJobNameOrderByStartedAtDesc(String jobName);

    // All runs for a job (for history)
    List<IngestionLog> findByJobNameOrderByStartedAtDesc(String jobName);
}
