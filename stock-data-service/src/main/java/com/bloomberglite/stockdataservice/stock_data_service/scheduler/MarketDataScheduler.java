package com.bloomberglite.stockdataservice.stock_data_service.scheduler;

import com.bloomberglite.stockdataservice.stock_data_service.ingestion.DailyPriceIngestionJob;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDate;

@Slf4j
// @Component         -- disabled: using macOS crontab + Python script instead (lighter weight for personal use)
// @EnableScheduling  -- re-enable both annotations to restore Spring-managed scheduling (e.g. for server deployment)
@RequiredArgsConstructor
public class MarketDataScheduler {

    private final DailyPriceIngestionJob dailyPriceIngestionJob;

    // Runs every weekday at 6:30 PM IST (1:00 PM UTC)
    // @Scheduled(cron = "0 30 18 * * MON-FRI", zone = "Asia/Kolkata")
    public void dailyPriceUpdate() {
        log.info("Scheduler triggered: daily price update for {}", LocalDate.now());
        dailyPriceIngestionJob.run(LocalDate.now());
    }
}
