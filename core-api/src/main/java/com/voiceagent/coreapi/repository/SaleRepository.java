package com.voiceagent.coreapi.repository;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import com.voiceagent.coreapi.model.Sale;
import com.voiceagent.coreapi.repository.projection.ProductTypeSalesProjection;
import com.voiceagent.coreapi.repository.projection.SellerSalesProjection;

public interface SaleRepository extends JpaRepository<Sale, Long> {

    List<Sale> findByProductTypeIgnoreCase(String productType);

    @Query("""
            select coalesce(sum(s.totalAmount), 0)
            from Sale s
            where s.saleDate = :date
            """)
    BigDecimal sumTotalAmountBySaleDate(@Param("date") LocalDate date);

    @Query("""
            select count(s)
            from Sale s
            where s.saleDate = :date
            """)
    long countBySaleDate(@Param("date") LocalDate date);

    @Query("""
            select coalesce(sum(s.quantity), 0)
            from Sale s
            where s.saleDate = :date
            """)
    long sumQuantityBySaleDate(@Param("date") LocalDate date);

    @Query("""
            select s.productType as productType,
                   count(s) as transactions,
                   coalesce(sum(s.quantity), 0) as unitsSold,
                   coalesce(sum(s.totalAmount), 0) as totalSales
            from Sale s
            group by s.productType
            order by totalSales desc
            """)
    List<ProductTypeSalesProjection> salesGroupedByProductType();

    @Query("""
            select s.sellerName as sellerName,
                   count(s) as transactions,
                   coalesce(sum(s.quantity), 0) as unitsSold,
                   coalesce(sum(s.totalAmount), 0) as totalSales
            from Sale s
            where s.saleDate between :from and :to
              and (:sellerName is null or lower(s.sellerName) = lower(:sellerName))
            group by s.sellerName
            order by totalSales desc
            """)
    List<SellerSalesProjection> salesBySellerBetween(
            @Param("from") LocalDate from,
            @Param("to") LocalDate to,
            @Param("sellerName") String sellerName);
}
