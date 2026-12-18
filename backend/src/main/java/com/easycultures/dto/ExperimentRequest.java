package com.easycultures.dto;

import jakarta.validation.constraints.*;

public record ExperimentRequest(
    @NotBlank String species,
    @NotBlank String explant,
    @NotBlank String formulationId,
    @Min(1) Integer explantsTested,
    @Min(0) Integer successfulExplants,
    Double multiplicationRate,
    Double rootingPercentage,
    String observations,
    String experimentDate
) {}
