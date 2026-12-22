package com.locatemate.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;

public record LendAssetRequest(
        @NotBlank(message = "Borrower name is required")
        @Size(max = 120)
        String borrowerName,
        @Size(max = 120)
        String borrowerContact,
        LocalDate expectedReturnDate,
        @Size(max = 500)
        String note
) {
}
