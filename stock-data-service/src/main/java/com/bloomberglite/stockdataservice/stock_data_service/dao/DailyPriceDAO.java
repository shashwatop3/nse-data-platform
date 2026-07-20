package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.entity.DailyPrice;
import com.bloomberglite.stockdataservice.stock_data_service.entity.DailyPriceId;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

public interface DailyPriceDAO extends JpaRepository<DailyPrice, DailyPriceId> {

    Page<DailyPrice> findByIdStockIdAndIdDateBetween(Integer stockId, LocalDate from, LocalDate to, Pageable pageable);

    List<DailyPrice> findByIdStockId(Integer stockId);

    // Fetch only the latest price row for a stock — efficient, no full table scan
    @Query("SELECT d FROM DailyPrice d WHERE d.id.stockId = :stockId AND d.id.date = (SELECT MAX(d2.id.date) FROM DailyPrice d2 WHERE d2.id.stockId = :stockId)")
    Optional<DailyPrice> findLatestByStockId(@Param("stockId") Integer stockId);

    // Second-latest price (for previousClose)
    @Query("SELECT d FROM DailyPrice d WHERE d.id.stockId = :stockId ORDER BY d.id.date DESC LIMIT 2")
    List<DailyPrice> findTop2ByStockIdOrderByDateDesc(@Param("stockId") Integer stockId);

    @Query("SELECT MAX(d.high) FROM DailyPrice d WHERE d.id.stockId = :stockId AND d.id.date >= :from")
    Optional<java.math.BigDecimal> find52wHigh(@Param("stockId") Integer stockId, @Param("from") LocalDate from);

    @Query("SELECT MIN(d.low) FROM DailyPrice d WHERE d.id.stockId = :stockId AND d.id.date >= :from")
    Optional<java.math.BigDecimal> find52wLow(@Param("stockId") Integer stockId, @Param("from") LocalDate from);
}
