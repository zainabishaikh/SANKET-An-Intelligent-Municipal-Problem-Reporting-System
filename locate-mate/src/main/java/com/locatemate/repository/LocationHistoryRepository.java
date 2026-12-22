package com.locatemate.repository;

import com.locatemate.model.LocationHistory;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

import java.util.List;

public interface LocationHistoryRepository extends JpaRepository<LocationHistory, Long> {

    List<LocationHistory> findByAssetIdOrderByLoggedAtDescIdDesc(Long assetId);

    @Query("SELECT h FROM LocationHistory h JOIN FETCH h.asset ORDER BY h.loggedAt DESC, h.id DESC")
    List<LocationHistory> findRecentWithAsset(Pageable pageable);
}
