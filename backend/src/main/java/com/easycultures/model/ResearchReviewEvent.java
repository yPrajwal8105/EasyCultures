package com.easycultures.model;

import jakarta.persistence.*;
import java.time.Instant;

@Entity
public class ResearchReviewEvent {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(nullable = false)
    private Long projectId;
    @Column(nullable = false)
    private String actorUsername;
    @Column(nullable = false)
    private String action;
    @Lob
    private String comments;
    @Column(nullable = false)
    private Instant occurredAt = Instant.now();

    public Long getId() { return id; }
    public Long getProjectId() { return projectId; }
    public void setProjectId(Long projectId) { this.projectId = projectId; }
    public String getActorUsername() { return actorUsername; }
    public void setActorUsername(String actorUsername) { this.actorUsername = actorUsername; }
    public String getAction() { return action; }
    public void setAction(String action) { this.action = action; }
    public String getComments() { return comments; }
    public void setComments(String comments) { this.comments = comments; }
    public Instant getOccurredAt() { return occurredAt; }
}
