package com.easycultures.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

public record AccountRegistrationRequest(
    @NotBlank @Pattern(regexp = "^[A-Za-z0-9._-]{3,50}$") String username,
    @NotBlank @Size(min = 12, max = 72) String password,
    @NotBlank @Pattern(regexp = "^(RESEARCHER|STUDENT|REVIEWER)$") String requestedRole
) {}
