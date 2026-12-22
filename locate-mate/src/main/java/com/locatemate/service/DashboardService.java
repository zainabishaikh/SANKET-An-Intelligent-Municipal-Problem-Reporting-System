package com.locatemate.service;

import com.locatemate.dto.AssetResponse;
import com.locatemate.dto.DashboardSummaryResponse;
import com.locatemate.dto.LocationHistoryResponse;
import com.locatemate.model.Asset;
import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;
import com.locatemate.repository.AssetRepository;
import com.locatemate.repository.LocationRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Service
public class DashboardService {

    private final AssetRepository assetRepository;
    private final LocationRepository locationRepository;
    private final AssetService assetService;

    public DashboardService(
            AssetRepository assetRepository,
            LocationRepository locationRepository,
            AssetService assetService
    ) {
        this.assetRepository = assetRepository;
        this.locationRepository = locationRepository;
        this.assetService = assetService;
    }

    @Transactional(readOnly = true)
    public DashboardSummaryResponse getSummary() {
        List<Asset> allAssets = assetRepository.findAll();
        long totalAssets = allAssets.size();
        long totalLocations = locationRepository.count();

        long storedCount = allAssets.stream().filter(a -> a.getStatus() == AssetStatus.STORED).count();
        long inUseCount = allAssets.stream().filter(a -> a.getStatus() == AssetStatus.IN_USE).count();
        long lentOutCount = allAssets.stream().filter(a -> a.getStatus() == AssetStatus.LENT_OUT).count();
        long missingCount = allAssets.stream().filter(a -> a.getStatus() == AssetStatus.MISSING).count();

        Map<String, Long> categoryBreakdown = new LinkedHashMap<>();
        for (AssetCategory cat : AssetCategory.values()) {
            long count = allAssets.stream().filter(a -> a.getCategory() == cat).count();
            if (count > 0) {
                categoryBreakdown.put(cat.name(), count);
            }
        }

        LocalDate today = LocalDate.now();
        LocalDate expiryCutoff = today.plusDays(60);

        List<AssetResponse> expiringAssets = assetRepository
                .findByExpiryDateIsNotNullAndExpiryDateLessThanEqualOrderByExpiryDateAsc(expiryCutoff)
                .stream()
                .map(assetService::toResponse)
                .toList();

        List<AssetResponse> overdueAssets = assetRepository
                .findByStatusAndExpectedReturnDateBeforeOrderByExpectedReturnDateAsc(AssetStatus.LENT_OUT, today)
                .stream()
                .map(assetService::toResponse)
                .toList();

        List<LocationHistoryResponse> recentActivity = assetService.getRecentHistory(12);

        return new DashboardSummaryResponse(
                totalAssets,
                totalLocations,
                storedCount,
                inUseCount,
                lentOutCount,
                missingCount,
                expiringAssets.size(),
                overdueAssets.size(),
                categoryBreakdown,
                expiringAssets,
                overdueAssets,
                recentActivity
        );
    }
}
