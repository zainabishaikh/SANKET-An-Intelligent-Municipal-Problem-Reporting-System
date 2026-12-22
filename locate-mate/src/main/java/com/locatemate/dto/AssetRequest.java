package com.locatemate.dto;

import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.math.BigDecimal;
import java.time.LocalDate;

public record AssetRequest(
        @NotBlank(message = "Asset name is required")
        @Size(max = 160, message = "Asset name must be at most 160 characters")
        String name,
        AssetCategory category,
        @Size(max = 120)
        String serialOrDocNumber,
        AssetStatus status,
        Long locationId,
        LocalDate purchaseOrIssueDate,
        LocalDate expiryDate,
        BigDecimal estimatedValue,
        @Size(max = 300)
        String tags,
        String notes
) {
}
