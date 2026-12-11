package com.voiceagent.coreapi.repository.projection;

import java.math.BigDecimal;

public interface ProductTypeSalesProjection {
    String getProductType();

    long getTransactions();

    long getUnitsSold();

    BigDecimal getTotalSales();
}
