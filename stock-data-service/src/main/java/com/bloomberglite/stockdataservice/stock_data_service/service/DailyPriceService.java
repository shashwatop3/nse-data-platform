package com.bloomberglite.stockdataservice.stock_data_service.service;

import com.bloomberglite.stockdataservice.stock_data_service.dao.DailyPriceDAO;
import com.bloomberglite.stockdataservice.stock_data_service.dto.LatestPriceResponse;
import com.bloomberglite.stockdataservice.stock_data_service.entity.DailyPrice;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

@Service
@RequiredArgsConstructor
public class DailyPriceService {

    private final DailyPriceDAO dailyPriceDAO;
    private final StockService stockService;

    public Page<DailyPrice> getPricesByDateRange(String isin, LocalDate from, LocalDate to, Pageable pageable) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return dailyPriceDAO.findByIdStockIdAndIdDateBetween(stockId, from, to, pageable);
    }

    public List<DailyPrice> getAllPrices(String isin) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        return dailyPriceDAO.findByIdStockId(stockId);
    }

    public Optional<LatestPriceResponse> getLatestPrice(String isin) {
        Integer stockId = stockService.resolveStockByIsin(isin).getId();
        List<DailyPrice> top2 = dailyPriceDAO.findTop2ByStockIdOrderByDateDesc(stockId);
        if (top2.isEmpty()) return Optional.empty();

        DailyPrice latest = top2.get(0);
        DailyPrice previous = top2.size() > 1 ? top2.get(1) : null;
        LocalDate from52w = latest.getId().getDate().minusYears(1);
        BigDecimal high52w = dailyPriceDAO.find52wHigh(stockId, from52w).orElse(latest.getHigh());
        BigDecimal low52w = dailyPriceDAO.find52wLow(stockId, from52w).orElse(latest.getLow());

        return Optional.of(LatestPriceResponse.from(latest, previous, high52w, low52w));
    }
}
