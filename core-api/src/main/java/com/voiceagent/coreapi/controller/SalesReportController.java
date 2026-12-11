package com.voiceagent.coreapi.controller;

import java.time.LocalDate;
import java.util.List;

import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.voiceagent.coreapi.dto.DailySalesReport;
import com.voiceagent.coreapi.dto.ProductTypeSalesReport;
import com.voiceagent.coreapi.dto.SaleResponse;
import com.voiceagent.coreapi.dto.SellerSalesReport;
import com.voiceagent.coreapi.service.SalesReportService;

@RestController
@RequestMapping("/api/reports/sales")
public class SalesReportController {

    private final SalesReportService salesReportService;

    public SalesReportController(SalesReportService salesReportService) {
        this.salesReportService = salesReportService;
    }

    @GetMapping("/daily")
    public DailySalesReport dailyReport(
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return salesReportService.getDailyReport(date);
    }

    @GetMapping("/items")
    public List<SaleResponse> salesByProductType(
            @RequestParam String productType,
            @RequestParam(required = false, defaultValue = "50") int limit) {
        return salesReportService.getSalesByProductType(productType, limit);
    }

    @GetMapping("/by-product-type")
    public List<ProductTypeSalesReport> salesGroupedByProductType() {
        return salesReportService.getSalesGroupedByProductType();
    }

    @GetMapping("/by-seller")
    public List<SellerSalesReport> salesBySeller(
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to,
            @RequestParam(required = false) String sellerName) {
        return salesReportService.getSalesBySeller(from, to, sellerName);
    }
}
