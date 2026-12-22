package com.locatemate.dto;

import com.locatemate.model.LocationType;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record LocationRequest(
        @NotBlank(message = "Location name is required")
        @Size(max = 120, message = "Location name must be at most 120 characters")
        String name,
        LocationType type,
        @Size(max = 500, message = "Description must be at most 500 characters")
        String description,
        Long parentId
) {
}
