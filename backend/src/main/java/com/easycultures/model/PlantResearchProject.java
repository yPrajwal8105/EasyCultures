package com.easycultures.model;

import jakarta.persistence.*;
import java.time.Instant;

@Entity
public class PlantResearchProject {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(nullable = false)
    private String species;
    private String variety;
    @Column(nullable = false)
    private String explant;
    @Column(length = 2000)
    private String objective;
    @Lob
    private String initiationFindings;
    @Lob
    private String multiplicationFindings;
    @Lob
    private String rootingFindings;
    @Lob
    private String overallFindings;
    @Lob
    private String conclusion;
    @Lob
    private String citationNotes;
    @Column(nullable = false)
    private String approvalStatus = "DRAFT";
    @Column(nullable = false)
    private String ownerUsername;
    @Lob
    private String reviewerComments;
    private Instant submittedAt;
    private Instant reviewedAt;
    private String reviewedBy;
    private Instant createdAt = Instant.now();
    private Instant updatedAt = Instant.now();

    public Long getId() { return id; }
    public String getSpecies() { return species; }
    public void setSpecies(String species) { this.species = species; }
    public String getVariety() { return variety; }
    public void setVariety(String variety) { this.variety = variety; }
    public String getExplant() { return explant; }
    public void setExplant(String explant) { this.explant = explant; }
    public String getObjective() { return objective; }
    public void setObjective(String objective) { this.objective = objective; }
    public String getInitiationFindings() { return initiationFindings; }
    public void setInitiationFindings(String initiationFindings) { this.initiationFindings = initiationFindings; }
    public String getMultiplicationFindings() { return multiplicationFindings; }
    public void setMultiplicationFindings(String multiplicationFindings) { this.multiplicationFindings = multiplicationFindings; }
    public String getRootingFindings() { return rootingFindings; }
    public void setRootingFindings(String rootingFindings) { this.rootingFindings = rootingFindings; }
    public String getOverallFindings() { return overallFindings; }
    public void setOverallFindings(String overallFindings) { this.overallFindings = overallFindings; }
    public String getConclusion() { return conclusion; }
    public void setConclusion(String conclusion) { this.conclusion = conclusion; }
    public String getCitationNotes() { return citationNotes; }
    public void setCitationNotes(String citationNotes) { this.citationNotes = citationNotes; }
    public String getApprovalStatus() { return approvalStatus; }
    public void setApprovalStatus(String approvalStatus) { this.approvalStatus = approvalStatus; }
    public String getOwnerUsername() { return ownerUsername; }
    public void setOwnerUsername(String ownerUsername) { this.ownerUsername = ownerUsername; }
    public String getReviewerComments() { return reviewerComments; }
    public void setReviewerComments(String reviewerComments) { this.reviewerComments = reviewerComments; }
    public Instant getSubmittedAt() { return submittedAt; }
    public void setSubmittedAt(Instant submittedAt) { this.submittedAt = submittedAt; }
    public Instant getReviewedAt() { return reviewedAt; }
    public void setReviewedAt(Instant reviewedAt) { this.reviewedAt = reviewedAt; }
    public String getReviewedBy() { return reviewedBy; }
    public void setReviewedBy(String reviewedBy) { this.reviewedBy = reviewedBy; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }
    public void setUpdatedAt(Instant updatedAt) { this.updatedAt = updatedAt; }
}
