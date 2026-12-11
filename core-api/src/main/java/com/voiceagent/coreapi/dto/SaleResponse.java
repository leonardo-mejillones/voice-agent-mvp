package com.voiceagent.coreapi.dto;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;

import com.voiceagent.coreapi.model.Sale;

public record SaleResponse(
        Long id,
        LocalDate saleDate,
        LocalDateTime saleDatetime,
        String productName,
        String productType,
        String brand,
        String sellerName,
        Integer quantity,
        BigDecimal unitPrice,
        BigDecimal totalAmount,
        String customerRegion,
        String paymentMethod) {

    public static SaleResponse from(Sale sale) {
        return new SaleResponse(
                sale.getId(),
                sale.getSaleDate(),
                sale.getSaleDatetime(),
                sale.getProductName(),
                sale.getProductType(),
                sale.getBrand(),
                sale.getSellerName(),
                sale.getQuantity(),
                sale.getUnitPrice(),
                sale.getTotalAmount(),
                sale.getCustomerRegion(),
                sale.getPaymentMethod());
    }
}
