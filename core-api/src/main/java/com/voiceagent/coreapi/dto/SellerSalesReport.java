package com.voiceagent.coreapi.dto;

import java.math.BigDecimal;
import java.time.LocalDate;

public record SellerSalesReport(
        String sellerName,
        LocalDate from,
        LocalDate to,
        long transactions,
        long unitsSold,
        BigDecimal totalSales) {
}
