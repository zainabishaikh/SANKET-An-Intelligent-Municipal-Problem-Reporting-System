package com.locatemate.repository;

import com.locatemate.model.Asset;
import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDate;
import java.util.List;

public interface AssetRepository extends JpaRepository<Asset, Long> {

    long countByLocationId(Long locationId);

    long countByStatus(AssetStatus status);

    @Query("SELECT a.location.id, COUNT(a) FROM Asset a WHERE a.location IS NOT NULL GROUP BY a.location.id")
    List<Object[]> countGroupedByLocationId();

    @Query("""
            SELECT a FROM Asset a
            LEFT JOIN FETCH a.location
            WHERE (:category IS NULL OR a.category = :category)
              AND (:status IS NULL OR a.status = :status)
              AND (:locationId IS NULL OR a.location.id = :locationId)
            ORDER BY a.updatedAt DESC
            """)
    List<Asset> findFiltered(
            @Param("category") AssetCategory category,
            @Param("status") AssetStatus status,
            @Param("locationId") Long locationId
    );

    List<Asset> findByExpiryDateIsNotNullAndExpiryDateLessThanEqualOrderByExpiryDateAsc(LocalDate cutoffDate);

    List<Asset> findByStatusAndExpectedReturnDateBeforeOrderByExpectedReturnDateAsc(AssetStatus status, LocalDate date);
}
