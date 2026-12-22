package com.locatemate.dto;

import jakarta.validation.constraints.Size;

public record ReturnAssetRequest(
        Long locationId,
        @Size(max = 500)
        String note
) {
}
