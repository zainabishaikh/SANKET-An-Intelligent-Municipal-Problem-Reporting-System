package com.locatemate.dto;

import com.locatemate.model.AssetCategory;
import com.locatemate.model.AssetStatus;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;

public record AssetResponse(
        Long id,
        String name,
        AssetCategory category,
        String serialOrDocNumber,
        AssetStatus status,
        Long locationId,
        String locationName,
        String locationPath,
        LocalDate purchaseOrIssueDate,
        LocalDate expiryDate,
        Boolean expiringSoon,
        Boolean expired,
        BigDecimal estimatedValue,
        String tags,
        String notes,
        String borrowerName,
        String borrowerContact,
        LocalDate lentDate,
        LocalDate expectedReturnDate,
        Boolean overdue,
        LocalDateTime createdAt,
        LocalDateTime updatedAt
) {
}
