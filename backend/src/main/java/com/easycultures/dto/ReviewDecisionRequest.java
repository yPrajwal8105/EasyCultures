package com.easycultures.dto;

import jakarta.validation.constraints.NotBlank;

public record ReviewDecisionRequest(
    @NotBlank String decision,
    String comments
) {}
