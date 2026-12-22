package com.locatemate.dto;

import com.locatemate.model.LocationType;

import java.time.LocalDateTime;

public record LocationResponse(
        Long id,
        String name,
        LocationType type,
        String description,
        Long parentId,
        String parentName,
        String fullPath,
        long assetCount,
        LocalDateTime createdAt
) {
}
