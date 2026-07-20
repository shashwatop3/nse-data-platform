package com.bloomberglite.stockdataservice.stock_data_service.dto;

import com.bloomberglite.stockdataservice.stock_data_service.entity.DailyPrice;
import lombok.Data;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;

@Data
public class LatestPriceResponse {

    private LocalDate date;
    private BigDecimal open;
    private BigDecimal high;
    private BigDecimal low;
    private BigDecimal close;
    private Long volume;
    private BigDecimal previousClose;
    private BigDecimal change;
    private BigDecimal changePercent;
    private BigDecimal high52w;
    private BigDecimal low52w;

    public static LatestPriceResponse from(DailyPrice latest, DailyPrice previous,
                                           BigDecimal high52w, BigDecimal low52w) {
        LatestPriceResponse r = new LatestPriceResponse();
        r.date = latest.getId().getDate();
        r.open = latest.getOpen();
        r.high = latest.getHigh();
        r.low = latest.getLow();
        r.close = latest.getClose();
        r.volume = latest.getVolume();
        r.high52w = high52w;
        r.low52w = low52w;

        if (previous != null && previous.getClose() != null && latest.getClose() != null) {
            r.previousClose = previous.getClose();
            r.change = latest.getClose().subtract(previous.getClose());
            if (previous.getClose().compareTo(BigDecimal.ZERO) != 0) {
                r.changePercent = r.change
                        .divide(previous.getClose(), 4, RoundingMode.HALF_UP)
                        .multiply(BigDecimal.valueOf(100));
            }
        }

        return r;
    }
}
