package com.voiceagent.coreapi.service;

import java.time.LocalDate;
import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import com.voiceagent.coreapi.dto.DailySalesReport;
import com.voiceagent.coreapi.dto.ProductTypeSalesReport;
import com.voiceagent.coreapi.dto.SaleResponse;
import com.voiceagent.coreapi.dto.SellerSalesReport;
import com.voiceagent.coreapi.repository.SaleRepository;

@Service
@Transactional(readOnly = true)
public class SalesReportService {

    private static final int MAX_PRODUCT_TYPE_LENGTH = 100;
    private static final int MAX_SELLER_LENGTH = 150;
    private static final int MAX_ITEMS_LIMIT = 200;
    private static final int MAX_SELLER_RANGE_DAYS = 366;

    private final SaleRepository saleRepository;

    public SalesReportService(SaleRepository saleRepository) {
        this.saleRepository = saleRepository;
    }

    public DailySalesReport getDailyReport(LocalDate date) {
        if (date == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "date is required");
        }
        return new DailySalesReport(
                date,
                saleRepository.countBySaleDate(date),
                saleRepository.sumQuantityBySaleDate(date),
                saleRepository.sumTotalAmountBySaleDate(date));
    }

    public List<SaleResponse> getSalesByProductType(String productType, int limit) {
        if (productType == null || productType.isBlank() || productType.trim().length() > MAX_PRODUCT_TYPE_LENGTH) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Invalid productType");
        }
        int safeLimit = Math.clamp(limit, 1, MAX_ITEMS_LIMIT);
        return saleRepository.findByProductTypeIgnoreCase(productType.trim()).stream()
                .limit(safeLimit)
                .map(SaleResponse::from)
                .toList();
    }

    public List<ProductTypeSalesReport> getSalesGroupedByProductType() {
        return saleRepository.salesGroupedByProductType().stream()
                .map(p -> new ProductTypeSalesReport(
                        p.getProductType(),
                        p.getTransactions(),
                        p.getUnitsSold(),
                        p.getTotalSales()))
                .toList();
    }

    public List<SellerSalesReport> getSalesBySeller(LocalDate from, LocalDate to, String sellerName) {
        if (from == null || to == null || to.isBefore(from)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Invalid date range");
        }
        if (from.plusDays(MAX_SELLER_RANGE_DAYS).isBefore(to)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Date range is too large");
        }
        String normalizedSeller = (sellerName == null || sellerName.isBlank()) ? null : sellerName.trim();
        if (normalizedSeller != null && normalizedSeller.length() > MAX_SELLER_LENGTH) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Invalid sellerName");
        }
        return saleRepository.salesBySellerBetween(from, to, normalizedSeller).stream()
                .map(p -> new SellerSalesReport(
                        p.getSellerName(),
                        from,
                        to,
                        p.getTransactions(),
                        p.getUnitsSold(),
                        p.getTotalSales()))
                .toList();
    }
}
