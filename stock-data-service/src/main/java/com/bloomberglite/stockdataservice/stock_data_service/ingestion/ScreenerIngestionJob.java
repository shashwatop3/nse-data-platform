package com.bloomberglite.stockdataservice.stock_data_service.ingestion;

import com.bloomberglite.stockdataservice.stock_data_service.dao.*;
import com.bloomberglite.stockdataservice.stock_data_service.entity.*;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.reactive.function.client.WebClient;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.*;

/**
 * Scrapes screener.in's company API to populate:
 *  - stocks (overview fields: market cap, PE, 52w high/low, etc.)
 *  - quarterly_results (income statement, balance sheet, cash flows, ratios)
 *  - corporate_actions (dividends, splits, bonuses)
 *  - shareholding_patterns
 *  - stock_peers
 *
 * Screener API: GET https://www.screener.in/api/company/{symbol}/
 * Returns JSON with sections: quarters, balance_sheet, cash_flows, ratios,
 *                             shareholding, peers, corporate_actions, about, etc.
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ScreenerIngestionJob {

    private static final String SCREENER_API = "https://www.screener.in/api/company/";
    private static final String JOB_NAME = "SCREENER_INGESTION";

    private final StockDAO stockDAO;
    private final QuarterlyResultDAO quarterlyResultDAO;
    private final CorporateActionDAO corporateActionDAO;
    private final ShareholdingPatternDAO shareholdingPatternDAO;
    private final StockPeerDAO stockPeerDAO;
    private final IngestionLogDAO ingestionLogDAO;
    private final WebClient webClient;
    private final ObjectMapper objectMapper;

    @Transactional
    public Map<String, Object> run(String symbol) {
        IngestionLog entry = new IngestionLog();
        entry.setJobName(JOB_NAME + "_" + symbol.toUpperCase());
        entry.setStartedAt(OffsetDateTime.now());
        entry.setStatus("RUNNING");
        ingestionLogDAO.save(entry);

        Map<String, Object> result = new HashMap<>();

        try {
            Stock stock = stockDAO.findStockBySymbol(symbol.toUpperCase())
                    .orElseThrow(() -> new IllegalArgumentException("Stock not found for symbol: " + symbol));

            String url = SCREENER_API + symbol.toUpperCase() + "/";
            log.info("Fetching screener data for {} from {}", symbol, url);

            String json = webClient.get()
                    .uri(url)
                    .header("Referer", "https://www.screener.in/")
                    .header("Accept", "application/json")
                    .retrieve()
                    .bodyToMono(String.class)
                    .block();

            if (json == null || json.isBlank()) {
                markFailed(entry, "Empty response from screener.in");
                result.put("error", "Empty response");
                return result;
            }

            JsonNode root = objectMapper.readTree(json);

            // 1. Update stock overview
            updateStockOverview(stock, root);
            stockDAO.save(stock);
            result.put("overviewUpdated", true);

            // 2. Quarterly results (income statement)
            int quartersInserted = upsertQuarterlyResults(stock, root, "quarters", "Q");
            result.put("quartersInserted", quartersInserted);

            // 3. Annual results (balance sheet section — yearly)
            int annualInserted = upsertQuarterlyResults(stock, root, "balance_sheet", "Annual");
            result.put("annualInserted", annualInserted);

            // 4. Cash flows
            int cashFlowInserted = upsertCashFlows(stock, root);
            result.put("cashFlowInserted", cashFlowInserted);

            // 5. Ratios
            int ratiosInserted = upsertRatios(stock, root);
            result.put("ratiosInserted", ratiosInserted);

            // 6. Corporate actions
            int actionsInserted = upsertCorporateActions(stock, root);
            result.put("corporateActionsInserted", actionsInserted);

            // 7. Shareholding pattern
            int shareholdingInserted = upsertShareholding(stock, root);
            result.put("shareholdingInserted", shareholdingInserted);

            // 8. Peers
            int peersInserted = upsertPeers(stock, root);
            result.put("peersInserted", peersInserted);

            int total = quartersInserted + annualInserted + cashFlowInserted + ratiosInserted
                    + actionsInserted + shareholdingInserted + peersInserted;
            markSuccess(entry, total, total);
            result.put("status", "SUCCESS");

        } catch (Exception e) {
            log.error("Screener ingestion failed for {}: {}", symbol, e.getMessage(), e);
            markFailed(entry, e.getMessage());
            result.put("status", "FAILED");
            result.put("error", e.getMessage());
        }

        return result;
    }

    // ── Overview ─────────────────────────────────────────────────────────────

    private void updateStockOverview(Stock stock, JsonNode root) {
        stock.setScreenerId(root.path("id").asInt(0) == 0 ? null : root.path("id").asInt());
        stock.setAbout(root.path("company_description").asText(null));
        stock.setWebsite(root.path("website").asText(null));
        stock.setBseCode(root.path("bse_code").asText(null));
        stock.setNseCode(root.path("nse_code").asText(null));
        stock.setUpdatedAt(OffsetDateTime.now());

        // Top-level ratios on screener are in a "ratios" or "top_ratios" list
        // Each element: {"name": "Market Cap", "value": "1,23,456"}
        JsonNode topRatios = root.path("top_ratios");
        if (topRatios.isArray()) {
            for (JsonNode ratio : topRatios) {
                String name = ratio.path("name").asText("").toLowerCase();
                String rawValue = ratio.path("value").asText("").trim();
                BigDecimal val = parseBigDecimal(rawValue);

                if (name.contains("market cap"))        stock.setMarketCap(val);
                else if (name.contains("current price")) stock.setCurrentPrice(val);
                else if (name.contains("52 week high"))  stock.setHigh52w(val);
                else if (name.contains("52 week low"))   stock.setLow52w(val);
                else if (name.equals("stock p/e") || name.contains("stock p/e")) stock.setStockPe(val);
                else if (name.contains("book value"))    stock.setBookValue(val);
                else if (name.contains("dividend yield")) stock.setDividendYield(val);
                else if (name.contains("roce"))          stock.setRoce(val);
                else if (name.contains("roe"))           stock.setRoe(val);
                else if (name.contains("face value"))    stock.setFaceValue(val);
            }
        }
    }

    // ── Quarterly / Income Statement ─────────────────────────────────────────

    /**
     * Screener returns financial tables as:
     * {
     *   "quarters": {
     *     "headers": ["", "Mar 2023", "Jun 2023", ...],
     *     "rows": [
     *       {"name": "Sales", "values": [null, 1234, 1345, ...]},
     *       {"name": "Expenses", "values": [null, 500, 600, ...]},
     *       ...
     *     ]
     *   }
     * }
     */
    private int upsertQuarterlyResults(Stock stock, JsonNode root, String section, String periodType) {
        JsonNode sectionNode = root.path(section);
        if (sectionNode.isMissingNode()) return 0;

        JsonNode headers = sectionNode.path("headers");
        JsonNode rows = sectionNode.path("rows");
        if (!headers.isArray() || !rows.isArray()) return 0;

        // Build column index → period label map (skip index 0 which is row name)
        List<String> periods = new ArrayList<>();
        for (int i = 1; i < headers.size(); i++) {
            periods.add(headers.get(i).asText(""));
        }

        // Extract row data by row name
        Map<String, List<String>> rowData = new LinkedHashMap<>();
        for (JsonNode row : rows) {
            String name = row.path("name").asText("").trim();
            JsonNode values = row.path("values");
            List<String> vals = new ArrayList<>();
            if (values.isArray()) {
                // First value is the row label — skip it
                for (int i = 1; i < values.size(); i++) {
                    vals.add(values.get(i).isNull() ? null : values.get(i).asText(null));
                }
            }
            rowData.put(name, vals);
        }

        String reportType = root.path("consolidated").asBoolean(false) ? "Consolidated" : "Standalone";
        int count = 0;

        for (int i = 0; i < periods.size(); i++) {
            String periodLabel = periods.get(i); // e.g. "Mar 2023"
            LocalDate periodDate = parsePeriodDate(periodLabel);
            if (periodDate == null) continue;

            final int idx = i;

            QuarterlyResultId id = new QuarterlyResultId();
            id.setStockId(stock.getId());
            id.setPeriodEndDate(periodDate);
            id.setPeriodType(periodType);
            id.setReportType(reportType);

            QuarterlyResult qr = quarterlyResultDAO.findById(id).orElse(new QuarterlyResult());
            qr.setId(id);
            qr.setStock(stock);

            // Income statement rows
            // Screener.in uses sector-specific row names for financial companies:
            //   Banks (PSB/Private):           "Interest Earned"
            //   NBFCs / Fin. Institutions:     "Revenue from operations"
            //   Mutual Fund Schemes:           "Total Income"
            //   Regular companies:             "Sales"
            qr.setSales(parseLong(coalesce(rowData, idx,
                    "Sales", "Interest Earned", "Revenue from operations", "Total Income")));

            // Expenses variants:
            //   Banks:                         "Interest Expended"
            //   NBFCs / MFIs:                  "Finance Cost", "Interest Expended"
            //   Mutual Fund Schemes:           "Total Expenses"
            //   Regular companies:             "Expenses"
            qr.setExpenses(parseLong(coalesce(rowData, idx,
                    "Expenses", "Interest Expended", "Finance Cost", "Total Expenses")));

            // Operating Profit: banks may show "Net Interest Income" or "Pre-Provisioning Profit"
            qr.setOperatingProfit(parseLong(coalesce(rowData, idx,
                    "Operating Profit", "Net Interest Income", "Pre-Provisioning Profit")));

            qr.setOpm(parseBigDecimal(getVal(rowData, "OPM %", idx)));
            qr.setOtherIncome(parseLong(getVal(rowData, "Other Income", idx)));

            // Interest: for banks this row is absent (it's their core expense captured above)
            qr.setInterest(parseLong(getVal(rowData, "Interest", idx)));

            // Depreciation: banks/NBFCs rarely show this separately; maps as-is
            qr.setDepreciation(parseLong(getVal(rowData, "Depreciation", idx)));

            qr.setPbt(parseLong(coalesce(rowData, idx,
                    "Profit before tax", "PBT")));
            qr.setTaxPercent(parseBigDecimal(getVal(rowData, "Tax %", idx)));
            qr.setNetProfit(parseLong(coalesce(rowData, idx,
                    "Net Profit", "Net Profit after minority interest and share of profit of associates")));
            qr.setEps(parseBigDecimal(getVal(rowData, "EPS in Rs", idx)));

            // Balance sheet rows (only present in "balance_sheet" section)
            qr.setEquityCapital(parseLong(getVal(rowData, "Equity Capital", idx)));
            qr.setReserves(parseLong(getVal(rowData, "Reserves", idx)));
            qr.setBorrowings(parseLong(getVal(rowData, "Borrowings", idx)));
            qr.setOtherLiabilities(parseLong(getVal(rowData, "Other Liabilities", idx)));
            qr.setTotalLiabilities(parseLong(getVal(rowData, "Total Liabilities", idx)));
            qr.setFixedAssets(parseLong(getVal(rowData, "Fixed Assets", idx)));
            qr.setCwip(parseLong(getVal(rowData, "CWIP", idx)));
            qr.setInvestments(parseLong(getVal(rowData, "Investments", idx)));
            qr.setOtherAssets(parseLong(getVal(rowData, "Other Assets", idx)));
            qr.setTotalAssets(parseLong(getVal(rowData, "Total Assets", idx)));

            quarterlyResultDAO.save(qr);
            count++;
        }

        return count;
    }

    // ── Cash Flows ────────────────────────────────────────────────────────────

    private int upsertCashFlows(Stock stock, JsonNode root) {
        JsonNode sectionNode = root.path("cash_flows");
        if (sectionNode.isMissingNode()) return 0;

        JsonNode headers = sectionNode.path("headers");
        JsonNode rows = sectionNode.path("rows");
        if (!headers.isArray() || !rows.isArray()) return 0;

        List<String> periods = new ArrayList<>();
        for (int i = 1; i < headers.size(); i++) {
            periods.add(headers.get(i).asText(""));
        }

        Map<String, List<String>> rowData = new LinkedHashMap<>();
        for (JsonNode row : rows) {
            String name = row.path("name").asText("").trim();
            JsonNode values = row.path("values");
            List<String> vals = new ArrayList<>();
            if (values.isArray()) {
                for (int i = 1; i < values.size(); i++) {
                    vals.add(values.get(i).isNull() ? null : values.get(i).asText(null));
                }
            }
            rowData.put(name, vals);
        }

        String reportType = root.path("consolidated").asBoolean(false) ? "Consolidated" : "Standalone";
        int count = 0;

        for (int i = 0; i < periods.size(); i++) {
            String periodLabel = periods.get(i);
            LocalDate periodDate = parsePeriodDate(periodLabel);
            if (periodDate == null) continue;

            final int idx = i;

            QuarterlyResultId id = new QuarterlyResultId();
            id.setStockId(stock.getId());
            id.setPeriodEndDate(periodDate);
            id.setPeriodType("Annual");
            id.setReportType(reportType);

            QuarterlyResult qr = quarterlyResultDAO.findById(id).orElse(new QuarterlyResult());
            qr.setId(id);
            qr.setStock(stock);

            qr.setCfo(parseLong(getVal(rowData, "Cash from Operating Activity", idx)));
            qr.setCfi(parseLong(getVal(rowData, "Cash from Investing Activity", idx)));
            qr.setCff(parseLong(getVal(rowData, "Cash from Financing Activity", idx)));
            qr.setNetCashFlow(parseLong(getVal(rowData, "Net Cash Flow", idx)));

            quarterlyResultDAO.save(qr);
            count++;
        }

        return count;
    }

    // ── Ratios ────────────────────────────────────────────────────────────────

    private int upsertRatios(Stock stock, JsonNode root) {
        JsonNode sectionNode = root.path("ratios");
        if (sectionNode.isMissingNode()) return 0;

        JsonNode headers = sectionNode.path("headers");
        JsonNode rows = sectionNode.path("rows");
        if (!headers.isArray() || !rows.isArray()) return 0;

        List<String> periods = new ArrayList<>();
        for (int i = 1; i < headers.size(); i++) {
            periods.add(headers.get(i).asText(""));
        }

        Map<String, List<String>> rowData = new LinkedHashMap<>();
        for (JsonNode row : rows) {
            String name = row.path("name").asText("").trim();
            JsonNode values = row.path("values");
            List<String> vals = new ArrayList<>();
            if (values.isArray()) {
                for (int i = 1; i < values.size(); i++) {
                    vals.add(values.get(i).isNull() ? null : values.get(i).asText(null));
                }
            }
            rowData.put(name, vals);
        }

        String reportType = root.path("consolidated").asBoolean(false) ? "Consolidated" : "Standalone";
        int count = 0;

        for (int i = 0; i < periods.size(); i++) {
            String periodLabel = periods.get(i);
            LocalDate periodDate = parsePeriodDate(periodLabel);
            if (periodDate == null) continue;

            final int idx = i;

            QuarterlyResultId id = new QuarterlyResultId();
            id.setStockId(stock.getId());
            id.setPeriodEndDate(periodDate);
            id.setPeriodType("Annual");
            id.setReportType(reportType);

            QuarterlyResult qr = quarterlyResultDAO.findById(id).orElse(new QuarterlyResult());
            qr.setId(id);
            qr.setStock(stock);

            qr.setDebtorDays(parseBigDecimal(getVal(rowData, "Debtor Days", idx)));
            qr.setInventoryDays(parseBigDecimal(getVal(rowData, "Inventory Days", idx)));
            qr.setDaysPayable(parseBigDecimal(getVal(rowData, "Days Payable", idx)));
            qr.setCashConversionCycle(parseBigDecimal(getVal(rowData, "Cash Conversion Cycle", idx)));
            qr.setWorkingCapitalDays(parseBigDecimal(getVal(rowData, "Working Capital Days", idx)));
            qr.setRoce(parseBigDecimal(getVal(rowData, "ROCE %", idx)));

            quarterlyResultDAO.save(qr);
            count++;
        }

        return count;
    }

    // ── Corporate Actions ─────────────────────────────────────────────────────

    /**
     * Screener returns corporate_actions as an array:
     * [{"date": "2024-01-15", "action": "Dividend - Rs 5.00 Per Share / 500%"}]
     */
    private int upsertCorporateActions(Stock stock, JsonNode root) {
        JsonNode actions = root.path("corporate_actions");
        if (!actions.isArray()) return 0;

        int count = 0;
        for (JsonNode action : actions) {
            try {
                String dateStr = action.path("date").asText(null);
                String actionText = action.path("action").asText(null);
                if (dateStr == null || actionText == null) continue;

                LocalDate exDate = LocalDate.parse(dateStr);
                String actionType = classifyAction(actionText);

                CorporateActionId id = new CorporateActionId();
                id.setStockId(stock.getId());
                id.setActionType(actionType);
                id.setExDate(exDate);

                CorporateAction ca = corporateActionDAO.findById(id).orElse(new CorporateAction());
                ca.setId(id);
                ca.setStock(stock);

                Map<String, Object> details = new HashMap<>();
                details.put("description", actionText);
                ca.setDetails(details);
                ca.setCreatedAt(OffsetDateTime.now());

                corporateActionDAO.save(ca);
                count++;
            } catch (Exception e) {
                log.warn("Skipping malformed corporate action: {}", action, e);
            }
        }
        return count;
    }

    private String classifyAction(String text) {
        String lower = text.toLowerCase();
        if (lower.contains("dividend")) return "DIVIDEND";
        if (lower.contains("split"))    return "SPLIT";
        if (lower.contains("bonus"))    return "BONUS";
        if (lower.contains("rights"))   return "RIGHTS";
        return "OTHER";
    }

    // ── Shareholding Pattern ──────────────────────────────────────────────────

    /**
     * Screener shareholding:
     * {
     *   "shareholding": {
     *     "quarters": ["Dec 2024", "Sep 2024", ...],
     *     "shareholding": [
     *       {"name": "Promoters", "values": [55.3, 55.1, ...]},
     *       {"name": "FIIs", "values": [12.1, 11.8, ...]},
     *       ...
     *     ]
     *   }
     * }
     */
    private int upsertShareholding(Stock stock, JsonNode root) {
        JsonNode sh = root.path("shareholding");
        if (sh.isMissingNode()) return 0;

        JsonNode quarters = sh.path("quarters");
        JsonNode rows = sh.path("shareholding");
        if (!quarters.isArray() || !rows.isArray()) return 0;

        List<String> periods = new ArrayList<>();
        for (JsonNode q : quarters) {
            periods.add(q.asText(""));
        }

        Map<String, List<BigDecimal>> rowData = new LinkedHashMap<>();
        for (JsonNode row : rows) {
            String name = row.path("name").asText("").trim();
            JsonNode values = row.path("values");
            List<BigDecimal> vals = new ArrayList<>();
            if (values.isArray()) {
                for (JsonNode v : values) {
                    vals.add(v.isNull() ? null : parseBigDecimal(v.asText()));
                }
            }
            rowData.put(name, vals);
        }

        int count = 0;
        for (int i = 0; i < periods.size(); i++) {
            String period = periods.get(i);
            final int idx = i;

            ShareholdingPatternId id = new ShareholdingPatternId();
            id.setStockId(stock.getId());
            id.setPeriod(period);

            ShareholdingPattern sp = shareholdingPatternDAO.findById(id).orElse(new ShareholdingPattern());
            sp.setId(id);
            sp.setStock(stock);

            sp.setPromoters(getShVal(rowData, "Promoters", idx));
            sp.setFii(getShVal(rowData, "FIIs", idx));
            sp.setDii(getShVal(rowData, "DIIs", idx));
            sp.setPublicHolding(getShVal(rowData, "Public", idx));
            sp.setOthers(getShVal(rowData, "Others", idx));

            shareholdingPatternDAO.save(sp);
            count++;
        }
        return count;
    }

    // ── Peers ─────────────────────────────────────────────────────────────────

    /**
     * Screener peers:
     * {
     *   "peers": [
     *     {"name": "Reliance Industries", "symbol": "RELIANCE", "cmp": 2800, "pe": 28.5, ...},
     *     ...
     *   ]
     * }
     */
    private int upsertPeers(Stock stock, JsonNode root) {
        JsonNode peers = root.path("peers");
        if (!peers.isArray()) return 0;

        // Delete old peers and re-insert fresh ones
        stockPeerDAO.deleteByStockId(stock.getId());

        int count = 0;
        for (JsonNode p : peers) {
            try {
                StockPeer peer = new StockPeer();
                peer.setStockId(stock.getId());
                peer.setPeerName(p.path("name").asText(null));
                peer.setPeerSymbol(p.path("symbol").asText(null));
                peer.setCmp(parseBigDecimal(p.path("cmp").asText(null)));
                peer.setPe(parseBigDecimal(p.path("pe").asText(null)));
                peer.setMarketCap(parseBigDecimal(p.path("market_cap").asText(null)));
                peer.setDivYield(parseBigDecimal(p.path("div_yield").asText(null)));
                peer.setNpQtr(parseBigDecimal(p.path("np_qtr").asText(null)));
                peer.setQtrProfitVar(parseBigDecimal(p.path("qtr_profit_var").asText(null)));
                peer.setSalesQtr(parseBigDecimal(p.path("sales_qtr").asText(null)));
                peer.setQtrSalesVar(parseBigDecimal(p.path("qtr_sales_var").asText(null)));
                peer.setRoce(parseBigDecimal(p.path("roce").asText(null)));
                peer.setUpdatedAt(OffsetDateTime.now());
                stockPeerDAO.save(peer);
                count++;
            } catch (Exception e) {
                log.warn("Skipping malformed peer entry: {}", p, e);
            }
        }
        return count;
    }

    // ── Helpers ───────────────────────────────────────────────────────────────

    /** Get value from rowData map at given column index, null-safe */
    private String getVal(Map<String, List<String>> rowData, String key, int idx) {
        List<String> vals = rowData.get(key);
        if (vals == null || idx >= vals.size()) return null;
        return vals.get(idx);
    }

    /** Try each key in order, return first non-null value — handles sector-specific row name variants */
    private String coalesce(Map<String, List<String>> rowData, int idx, String... keys) {
        for (String key : keys) {
            String val = getVal(rowData, key, idx);
            if (val != null) return val;
        }
        return null;
    }

    private BigDecimal getShVal(Map<String, List<BigDecimal>> rowData, String key, int idx) {
        List<BigDecimal> vals = rowData.get(key);
        if (vals == null || idx >= vals.size()) return null;
        return vals.get(idx);
    }

    /**
     * Parse "Mar 2023" → LocalDate(2023-03-31)
     * Parse "Jun 2023" → LocalDate(2023-06-30)
     * Parse "Mar 2024" → LocalDate(2024-03-31)
     */
    private LocalDate parsePeriodDate(String period) {
        if (period == null || period.isBlank()) return null;
        try {
            // Screener uses "MMM yyyy" e.g. "Mar 2023"
            DateTimeFormatter fmt = DateTimeFormatter.ofPattern("MMM yyyy", Locale.ENGLISH);
            // Parse to first day of month, then go to last day
            java.time.YearMonth ym = java.time.YearMonth.parse(period.trim(), fmt);
            return ym.atEndOfMonth();
        } catch (Exception e) {
            log.warn("Could not parse period date: '{}'", period);
            return null;
        }
    }

    /** Remove commas/% signs and parse to BigDecimal */
    private BigDecimal parseBigDecimal(String val) {
        if (val == null) return null;
        try {
            String cleaned = val.replaceAll("[,%₹]", "").trim();
            if (cleaned.isBlank() || cleaned.equals("-") || cleaned.equals("--")) return null;
            return new BigDecimal(cleaned);
        } catch (Exception e) {
            return null;
        }
    }

    private Long parseLong(String val) {
        if (val == null) return null;
        try {
            String cleaned = val.replaceAll("[,%₹]", "").trim();
            if (cleaned.isBlank() || cleaned.equals("-") || cleaned.equals("--")) return null;
            // Values may be decimals (screener returns Crores with decimals)
            return new BigDecimal(cleaned).longValue();
        } catch (Exception e) {
            return null;
        }
    }

    private void markSuccess(IngestionLog entry, int fetched, int inserted) {
        entry.setStatus("SUCCESS");
        entry.setRecordsFetched(fetched);
        entry.setRecordsInserted(inserted);
        entry.setCompletedAt(OffsetDateTime.now());
        ingestionLogDAO.save(entry);
    }

    private void markFailed(IngestionLog entry, String error) {
        entry.setStatus("FAILED");
        entry.setErrorMessage(error);
        entry.setCompletedAt(OffsetDateTime.now());
        ingestionLogDAO.save(entry);
    }
}
