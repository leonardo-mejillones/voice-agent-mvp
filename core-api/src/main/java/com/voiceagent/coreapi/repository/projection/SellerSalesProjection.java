package com.voiceagent.coreapi.repository.projection;

import java.math.BigDecimal;

public interface SellerSalesProjection {
    String getSellerName();

    long getTransactions();

    long getUnitsSold();

    BigDecimal getTotalSales();
}
