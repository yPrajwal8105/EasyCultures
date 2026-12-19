package com.easycultures.controller;

import com.easycultures.dto.AccountRegistrationRequest;
import com.easycultures.dto.AccountRequestDecision;
import com.easycultures.model.WorkspaceAccount;
import com.easycultures.repository.WorkspaceAccountRepository;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/auth")
@CrossOrigin(origins = {"http://localhost:5173", "http://127.0.0.1:5173"})
public class AccountController {
    private final WorkspaceAccountRepository accounts;
    private final PasswordEncoder passwordEncoder;

    public AccountController(WorkspaceAccountRepository accounts, PasswordEncoder passwordEncoder) {
        this.accounts = accounts;
        this.passwordEncoder = passwordEncoder;
    }

    @PostMapping("/register")
    @ResponseStatus(HttpStatus.CREATED)
    public Map<String, String> register(@Valid @RequestBody AccountRegistrationRequest request) {
        String username = request.username().toLowerCase();
        if (request.password().getBytes(StandardCharsets.UTF_8).length > 72) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Password must be no more than 72 UTF-8 bytes");
        }
        if (accounts.existsByUsernameIgnoreCase(username)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "That username is already in use");
        }
        WorkspaceAccount account = new WorkspaceAccount();
        account.setUsername(username);
        account.setPasswordHash(passwordEncoder.encode(request.password()));
        account.setRequestedRole(request.requestedRole());
        boolean authorityRequest = "REVIEWER".equals(request.requestedRole());
        account.setRole(authorityRequest ? "STUDENT" : request.requestedRole());
        account.setStatus(authorityRequest ? "PENDING" : "ACTIVE");
        accounts.save(account);
        return Map.of(
            "username", username,
            "status", account.getStatus(),
            "message", authorityRequest
                ? "Your Authority account request was sent for approval. You can sign in after an existing Authority approves it."
                : "Your account is ready. You can sign in now."
        );
    }

    @GetMapping("/account-requests")
    @PreAuthorize("hasRole('REVIEWER')")
    public List<Map<String, Object>> pendingAccountRequests() {
        return accounts.findByStatusOrderByCreatedAtAsc("PENDING").stream()
            .filter(account -> "REVIEWER".equals(account.getRequestedRole()))
            .map(this::accountSummary)
            .toList();
    }

    @PostMapping("/account-requests/{username}/approve")
    @PreAuthorize("hasRole('REVIEWER')")
    @Transactional
    public Map<String, Object> approveAccountRequest(@PathVariable String username, Authentication authentication) {
        WorkspaceAccount account = pendingAccount(username);
        account.setRole(account.getRequestedRole());
        account.setStatus("ACTIVE");
        account.setReviewedBy(authentication.getName());
        account.setReviewedAt(Instant.now());
        account.setReviewComments(null);
        return accountSummary(accounts.save(account));
    }

    @PostMapping("/account-requests/{username}/reject")
    @PreAuthorize("hasRole('REVIEWER')")
    @Transactional
    public Map<String, Object> rejectAccountRequest(@PathVariable String username,
                                                     @RequestBody AccountRequestDecision decision,
                                                     Authentication authentication) {
        if (decision.comments() == null || decision.comments().isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Add a reason when rejecting an account request");
        }
        WorkspaceAccount account = pendingAccount(username);
        account.setStatus("REJECTED");
        account.setReviewedBy(authentication.getName());
        account.setReviewedAt(Instant.now());
        account.setReviewComments(decision.comments().trim());
        return accountSummary(accounts.save(account));
    }

    private WorkspaceAccount pendingAccount(String username) {
        WorkspaceAccount account = accounts.findById(username.toLowerCase())
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Account request not found"));
        if (!"PENDING".equals(account.getStatus())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "This account request has already been reviewed");
        }
        if (!"REVIEWER".equals(account.getRequestedRole())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Only Authority account requests can be reviewed here");
        }
        return account;
    }

    private Map<String, Object> accountSummary(WorkspaceAccount account) {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("username", account.getUsername());
        summary.put("requestedRole", account.getRequestedRole());
        summary.put("status", account.getStatus());
        summary.put("createdAt", account.getCreatedAt());
        summary.put("reviewedBy", account.getReviewedBy());
        summary.put("reviewedAt", account.getReviewedAt());
        summary.put("reviewComments", account.getReviewComments());
        return summary;
    }
}
