package com.easycultures.model;

import jakarta.persistence.*;
import java.time.Instant;

@Entity
public class PlantAnalysis {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    private String species;
    private String variety;
    private String explant;
    private String stage;
    private String objective;
    private Instant createdAt = Instant.now();
    @Lob
    private String dataJson;

    public PlantAnalysis() {}
    public Long getId() { return id; }
    public void setId(Long id) { this.id = id; }
    public String getSpecies() { return species; }
    public void setSpecies(String species) { this.species = species; }
    public String getVariety() { return variety; }
    public void setVariety(String variety) { this.variety = variety; }
    public String getExplant() { return explant; }
    public void setExplant(String explant) { this.explant = explant; }
    public String getStage() { return stage; }
    public void setStage(String stage) { this.stage = stage; }
    public String getObjective() { return objective; }
    public void setObjective(String objective) { this.objective = objective; }
    public Instant getCreatedAt() { return createdAt; }
    public void setCreatedAt(Instant createdAt) { this.createdAt = createdAt; }
    public String getDataJson() { return dataJson; }
    public void setDataJson(String dataJson) { this.dataJson = dataJson; }
}
