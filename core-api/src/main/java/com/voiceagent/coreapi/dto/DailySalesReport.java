package com.voiceagent.coreapi.dto;

import java.math.BigDecimal;
import java.time.LocalDate;

public record DailySalesReport(
        LocalDate date,
        long transactions,
        long unitsSold,
        BigDecimal totalSales) {
}
