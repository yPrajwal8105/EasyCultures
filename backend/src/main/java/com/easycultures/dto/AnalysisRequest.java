package com.easycultures.dto;

import jakarta.validation.constraints.NotBlank;

public record AnalysisRequest(
    @NotBlank String species,
    String variety,
    @NotBlank String explant,
    @NotBlank String stage,
    String objective
) {}
