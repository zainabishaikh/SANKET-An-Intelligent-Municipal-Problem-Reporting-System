package com.locatemate.dto;

import com.locatemate.model.HistoryEventType;

import java.time.LocalDateTime;

public record LocationHistoryResponse(
        Long id,
        Long assetId,
        String assetName,
        HistoryEventType eventType,
        String fromLocationPath,
        String toLocationPath,
        String previousStatus,
        String newStatus,
        String actorOrBorrower,
        String note,
        LocalDateTime loggedAt
) {
}
