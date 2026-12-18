package com.easycultures.model;

import jakarta.persistence.*;
import java.time.LocalDate;

@Entity
public class Experiment {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    private String species;
    private String explant;
    private String formulationId;
    private Integer explantsTested;
    private Integer successfulExplants;
    private Double multiplicationRate;
    private Double rootingPercentage;
    private LocalDate experimentDate;
    @Column(length = 2000)
    private String observations;
    private String validationStatus = "EXPERIMENTALLY_TESTED";

    public Experiment() {}
    public Long getId() { return id; } public void setId(Long id) { this.id = id; }
    public String getSpecies() { return species; } public void setSpecies(String species) { this.species = species; }
    public String getExplant() { return explant; } public void setExplant(String explant) { this.explant = explant; }
    public String getFormulationId() { return formulationId; } public void setFormulationId(String formulationId) { this.formulationId = formulationId; }
    public Integer getExplantsTested() { return explantsTested; } public void setExplantsTested(Integer explantsTested) { this.explantsTested = explantsTested; }
    public Integer getSuccessfulExplants() { return successfulExplants; } public void setSuccessfulExplants(Integer successfulExplants) { this.successfulExplants = successfulExplants; }
    public Double getMultiplicationRate() { return multiplicationRate; } public void setMultiplicationRate(Double multiplicationRate) { this.multiplicationRate = multiplicationRate; }
    public Double getRootingPercentage() { return rootingPercentage; } public void setRootingPercentage(Double rootingPercentage) { this.rootingPercentage = rootingPercentage; }
    public LocalDate getExperimentDate() { return experimentDate; } public void setExperimentDate(LocalDate experimentDate) { this.experimentDate = experimentDate; }
    public String getObservations() { return observations; } public void setObservations(String observations) { this.observations = observations; }
    public String getValidationStatus() { return validationStatus; } public void setValidationStatus(String validationStatus) { this.validationStatus = validationStatus; }
}
