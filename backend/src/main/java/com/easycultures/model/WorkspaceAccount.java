package com.easycultures.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import java.time.Instant;

@Entity
public class WorkspaceAccount {
    @Id
    @Column(length = 50)
    private String username;
    @Column(nullable = false)
    private String passwordHash;
    @Column(nullable = false)
    private String requestedRole;
    @Column(nullable = false)
    private String role;
    @Column(nullable = false)
    private String status;
    @Column(nullable = false)
    private Instant createdAt = Instant.now();
    private String reviewedBy;
    private Instant reviewedAt;
    @Column(length = 2000)
    private String reviewComments;
    @Column(nullable = false)
    private boolean environmentProvisioned;

    public WorkspaceAccount() {}

    public String getUsername() { return username; }
    public void setUsername(String username) { this.username = username; }
    public String getPasswordHash() { return passwordHash; }
    public void setPasswordHash(String passwordHash) { this.passwordHash = passwordHash; }
    public String getRequestedRole() { return requestedRole; }
    public void setRequestedRole(String requestedRole) { this.requestedRole = requestedRole; }
    public String getRole() { return role; }
    public void setRole(String role) { this.role = role; }
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
    public Instant getCreatedAt() { return createdAt; }
    public void setCreatedAt(Instant createdAt) { this.createdAt = createdAt; }
    public String getReviewedBy() { return reviewedBy; }
    public void setReviewedBy(String reviewedBy) { this.reviewedBy = reviewedBy; }
    public Instant getReviewedAt() { return reviewedAt; }
    public void setReviewedAt(Instant reviewedAt) { this.reviewedAt = reviewedAt; }
    public String getReviewComments() { return reviewComments; }
    public void setReviewComments(String reviewComments) { this.reviewComments = reviewComments; }
    public boolean isEnvironmentProvisioned() { return environmentProvisioned; }
    public void setEnvironmentProvisioned(boolean environmentProvisioned) { this.environmentProvisioned = environmentProvisioned; }
}
