package com.voiceagent.coreapi.dto;

import java.math.BigDecimal;

public record ProductTypeSalesReport(
        String productType,
        long transactions,
        long unitsSold,
        BigDecimal totalSales) {
}
