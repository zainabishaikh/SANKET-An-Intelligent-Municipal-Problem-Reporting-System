package com.locatemate.dto;

import com.locatemate.model.AssetStatus;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public record StatusChangeRequest(
        @NotNull(message = "Status is required")
        AssetStatus status,
        @Size(max = 500)
        String note
) {
}
