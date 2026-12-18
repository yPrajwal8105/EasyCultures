package com.easycultures.dto;

import jakarta.validation.constraints.NotBlank;

public record ResearchProjectRequest(
    @NotBlank String species,
    String variety,
    @NotBlank String explant,
    String objective,
    String initiationFindings,
    String multiplicationFindings,
    String rootingFindings,
    String overallFindings,
    String conclusion,
    String citationNotes
) {}
