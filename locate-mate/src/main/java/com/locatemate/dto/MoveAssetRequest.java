package com.locatemate.dto;

import com.locatemate.model.AssetStatus;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public record MoveAssetRequest(
        @NotNull(message = "Target locationId is required")
        Long locationId,
        AssetStatus status,
        @Size(max = 500)
        String note
) {
}
