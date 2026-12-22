package com.locatemate.dto;

import java.util.List;
import java.util.Map;

public record DashboardSummaryResponse(
        long totalAssets,
        long totalLocations,
        long storedCount,
        long inUseCount,
        long lentOutCount,
        long missingCount,
        long expiringSoonCount,
        long overdueReturnsCount,
        Map<String, Long> categoryBreakdown,
        List<AssetResponse> expiringAssets,
        List<AssetResponse> overdueAssets,
        List<LocationHistoryResponse> recentActivity
) {
}
