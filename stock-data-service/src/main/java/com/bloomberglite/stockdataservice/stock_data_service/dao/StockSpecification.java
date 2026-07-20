package com.bloomberglite.stockdataservice.stock_data_service.dao;

import com.bloomberglite.stockdataservice.stock_data_service.dto.ScreenerFilter;
import com.bloomberglite.stockdataservice.stock_data_service.entity.Stock;
import jakarta.persistence.criteria.Predicate;
import org.springframework.data.jpa.domain.Specification;

import java.util.ArrayList;
import java.util.List;

public class StockSpecification {

    private StockSpecification() {}

    public static Specification<Stock> fromFilter(ScreenerFilter f) {
        return (root, query, cb) -> {
            List<Predicate> predicates = new ArrayList<>();

            // Always filter active stocks only
            predicates.add(cb.isTrue(root.get("isActive")));

            // Valuation
            if (f.getMinPe() != null)
                predicates.add(cb.greaterThanOrEqualTo(root.get("stockPe"), f.getMinPe()));
            if (f.getMaxPe() != null)
                predicates.add(cb.lessThanOrEqualTo(root.get("stockPe"), f.getMaxPe()));

            // Profitability
            if (f.getMinRoe() != null)
                predicates.add(cb.greaterThanOrEqualTo(root.get("roe"), f.getMinRoe()));
            if (f.getMinRoce() != null)
                predicates.add(cb.greaterThanOrEqualTo(root.get("roce"), f.getMinRoce()));

            // Size
            if (f.getMinMarketCap() != null)
                predicates.add(cb.greaterThanOrEqualTo(root.get("marketCap"), f.getMinMarketCap()));
            if (f.getMaxMarketCap() != null)
                predicates.add(cb.lessThanOrEqualTo(root.get("marketCap"), f.getMaxMarketCap()));

            // Category
            if (f.getSector() != null && !f.getSector().isBlank())
                predicates.add(cb.equal(root.get("sector"), f.getSector()));
            if (f.getIsFno() != null)
                predicates.add(cb.equal(root.get("isFno"), f.getIsFno()));

            return cb.and(predicates.toArray(new Predicate[0]));
        };
    }
}
