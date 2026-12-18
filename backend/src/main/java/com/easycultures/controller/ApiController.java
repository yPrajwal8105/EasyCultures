package com.easycultures.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.easycultures.dto.*;
import com.easycultures.model.*;
import com.easycultures.repository.*;
import jakarta.validation.Valid;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.Sort;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.io.IOException;
import java.time.Instant;
import java.time.LocalDate;
import java.util.*;

@RestController
@RequestMapping("/api")
@CrossOrigin(origins = {"http://localhost:5173", "http://127.0.0.1:5173"})
public class ApiController {
    private static final ObjectMapper JSON_MAPPER = new ObjectMapper();
    private static final HttpClient AI_HTTP_CLIENT = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_1_1)
        .connectTimeout(java.time.Duration.ofSeconds(10))
        .build();
    private final PlantAnalysisRepository analyses;
    private final ExperimentRepository experiments;
    private final PlantResearchProjectRepository researchProjects;
    private final ResearchReviewEventRepository reviewEvents;
    @Value("${easycultures.ai-service.url:http://localhost:8000}")
    private String aiServiceUrl;
    @Value("${easycultures.ai-service.token:}")
    private String aiServiceToken;

    public ApiController(PlantAnalysisRepository analyses, ExperimentRepository experiments,
                         PlantResearchProjectRepository researchProjects,
                         ResearchReviewEventRepository reviewEvents) {
        this.analyses = analyses;
        this.experiments = experiments;
        this.researchProjects = researchProjects;
        this.reviewEvents = reviewEvents;
    }

    @GetMapping("/session")
    public Map<String, String> session(Authentication authentication) {
        String role = authentication.getAuthorities().stream()
            .map(authority -> authority.getAuthority().replace("ROLE_", ""))
            .findFirst()
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.FORBIDDEN));
        return Map.of("username", authentication.getName(), "role", role);
    }

    @GetMapping("/research-projects")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER', 'STUDENT')")
    public List<PlantResearchProject> getResearchProjects(Authentication authentication) {
        Sort sort = Sort.by(Sort.Direction.DESC, "updatedAt");
        if (hasRole(authentication, "REVIEWER")) return researchProjects.findAll(sort);
        if (hasRole(authentication, "STUDENT")) return researchProjects.findByApprovalStatus("APPROVED", sort);
        return researchProjects.findByOwnerUsername(authentication.getName(), sort);
    }

    @PostMapping("/research-projects")
    @ResponseStatus(HttpStatus.CREATED)
    @PreAuthorize("hasRole('RESEARCHER')")
    @Transactional
    public PlantResearchProject createResearchProject(@Valid @RequestBody ResearchProjectRequest request,
                                                       Authentication authentication) {
        PlantResearchProject project = new PlantResearchProject();
        updateResearchProject(project, request);
        project.setOwnerUsername(authentication.getName());
        project.setUpdatedAt(Instant.now());
        PlantResearchProject saved = researchProjects.save(project);
        recordReviewEvent(saved.getId(), authentication.getName(), "CREATED", null);
        return saved;
    }

    @PutMapping("/research-projects/{id}")
    @PreAuthorize("hasRole('RESEARCHER')")
    @Transactional
    public PlantResearchProject updateResearchProject(@PathVariable Long id,
                                                       @Valid @RequestBody ResearchProjectRequest request,
                                                       Authentication authentication) {
        PlantResearchProject project = ownedResearchProject(id, authentication);
        if (!List.of("DRAFT", "REJECTED").contains(project.getApprovalStatus())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Submitted or approved research cannot be edited");
        }
        updateResearchProject(project, request);
        project.setApprovalStatus("DRAFT");
        project.setReviewerComments(null);
        project.setReviewedBy(null);
        project.setReviewedAt(null);
        project.setUpdatedAt(Instant.now());
        PlantResearchProject saved = researchProjects.save(project);
        recordReviewEvent(saved.getId(), authentication.getName(), "UPDATED", null);
        return saved;
    }

    @PostMapping("/research-projects/{id}/submit")
    @PreAuthorize("hasRole('RESEARCHER')")
    @Transactional
    public PlantResearchProject submitResearchProject(@PathVariable Long id, Authentication authentication) {
        PlantResearchProject project = ownedResearchProject(id, authentication);
        if (!List.of("DRAFT", "REJECTED").contains(project.getApprovalStatus())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Only draft or rejected research can be submitted");
        }
        boolean hasStageFinding = List.of(project.getInitiationFindings(), project.getMultiplicationFindings(), project.getRootingFindings())
            .stream().anyMatch(value -> value != null && !value.isBlank());
        if (!hasStageFinding || project.getCitationNotes() == null || project.getCitationNotes().isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Add at least one stage finding and a reference before submitting for review");
        }
        project.setApprovalStatus("SUBMITTED");
        project.setSubmittedAt(Instant.now());
        project.setReviewerComments(null);
        project.setReviewedBy(null);
        project.setReviewedAt(null);
        project.setUpdatedAt(Instant.now());
        PlantResearchProject saved = researchProjects.save(project);
        recordReviewEvent(saved.getId(), authentication.getName(), "SUBMITTED", null);
        return saved;
    }

    @PostMapping("/research-projects/{id}/review")
    @PreAuthorize("hasRole('REVIEWER')")
    @Transactional
    public PlantResearchProject reviewResearchProject(@PathVariable Long id,
                                                       @Valid @RequestBody ReviewDecisionRequest request,
                                                       Authentication authentication) {
        PlantResearchProject project = researchProjects.findById(id)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Research project not found"));
        if (!"SUBMITTED".equals(project.getApprovalStatus())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Only submitted research can be reviewed");
        }
        String decision = request.decision().trim().toUpperCase(Locale.ROOT);
        if (!List.of("APPROVE", "REJECT").contains(decision)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Decision must be APPROVE or REJECT");
        }
        if ("REJECT".equals(decision) && (request.comments() == null || request.comments().isBlank())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Add reviewer comments when rejecting research");
        }
        String status = "APPROVE".equals(decision) ? "APPROVED" : "REJECTED";
        project.setApprovalStatus(status);
        project.setReviewerComments(request.comments());
        project.setReviewedBy(authentication.getName());
        project.setReviewedAt(Instant.now());
        project.setUpdatedAt(Instant.now());
        PlantResearchProject saved = researchProjects.save(project);
        recordReviewEvent(saved.getId(), authentication.getName(), status, request.comments());
        return saved;
    }

    @GetMapping("/research-projects/{id}/review-history")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER')")
    public List<ResearchReviewEvent> reviewHistory(@PathVariable Long id, Authentication authentication) {
        PlantResearchProject project = researchProjects.findById(id)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Research project not found"));
        if (!hasRole(authentication, "REVIEWER") && !project.getOwnerUsername().equals(authentication.getName())) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Research project not found");
        }
        return reviewEvents.findByProjectIdOrderByOccurredAtDesc(id);
    }

    private PlantResearchProject ownedResearchProject(Long id, Authentication authentication) {
        PlantResearchProject project = researchProjects.findById(id)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Research project not found"));
        if (!authentication.getName().equals(project.getOwnerUsername())) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Research project not found");
        }
        return project;
    }

    private boolean hasRole(Authentication authentication, String role) {
        return authentication.getAuthorities().stream()
            .anyMatch(authority -> authority.getAuthority().equals("ROLE_" + role));
    }

    private void recordReviewEvent(Long projectId, String actor, String action, String comments) {
        ResearchReviewEvent event = new ResearchReviewEvent();
        event.setProjectId(projectId);
        event.setActorUsername(actor);
        event.setAction(action);
        event.setComments(comments);
        reviewEvents.save(event);
    }

    private void updateResearchProject(PlantResearchProject project, ResearchProjectRequest request) {
        project.setSpecies(request.species());
        project.setVariety(request.variety());
        project.setExplant(request.explant());
        project.setObjective(request.objective());
        project.setInitiationFindings(request.initiationFindings());
        project.setMultiplicationFindings(request.multiplicationFindings());
        project.setRootingFindings(request.rootingFindings());
        project.setOverallFindings(request.overallFindings());
        project.setConclusion(request.conclusion());
        project.setCitationNotes(request.citationNotes());
    }

    @GetMapping("/dashboard")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER')")
    public Map<String, Object> dashboard() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("paperCount", 0);
        result.put("formulationCount", 0);
        result.put("speciesCount", analyses.count());
        result.put("experimentCount", experiments.count());
        result.put("analyses", analyses.findAll());
        result.put("experiments", experiments.findAll());
        return result;
    }

    @PostMapping("/analyses")
    @PreAuthorize("hasRole('RESEARCHER')")
    public Map<String, Object> createAnalysis(@Valid @RequestBody AnalysisRequest request) {
        PlantAnalysis analysis = new PlantAnalysis();
        analysis.setSpecies(request.species());
        analysis.setVariety(request.variety());
        analysis.setExplant(request.explant());
        analysis.setStage(request.stage());
        analysis.setObjective(request.objective());
        analysis.setDataJson("{\"evidenceType\":\"SYNTHETIC_DEMO\",\"note\":\"No published findings are implied by this demo response.\"}");
        analyses.save(analysis);

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("id", analysis.getId());
        response.put("species", analysis.getSpecies());
        response.put("explant", analysis.getExplant());
        response.put("stage", analysis.getStage());
        response.put("status", "AWAITING_LITERATURE_ANALYSIS");
        response.put("evidenceType", "SYNTHETIC_DEMO");
        response.put("message", "Analysis created. Search literature and select papers for evidence extraction.");
        return response;
    }

    @GetMapping("/analyses")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER')")
    public List<PlantAnalysis> getAnalyses() {
        return analyses.findAll();
    }

    @GetMapping("/literature/search")
    public Map<String, Object> searchLiterature(@RequestParam(defaultValue = "") String q) {
        if (q.isBlank()) return Map.of("results", List.of(), "message", "Enter a search query");
        try {
            String url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
                + "?query=" + java.net.URLEncoder.encode(q + " AND OPEN_ACCESS:Y", java.nio.charset.StandardCharsets.UTF_8)
                + "&format=json&pageSize=15";
            HttpRequest request = HttpRequest.newBuilder(URI.create(url))
                .header("Accept", "application/json")
                .timeout(java.time.Duration.ofSeconds(20))
                .GET().build();
            HttpResponse<String> response = HttpClient.newHttpClient()
                .send(request, HttpResponse.BodyHandlers.ofString());
            return Map.of("query", q, "source", "Europe PMC", "raw", response.body());
        } catch (Exception e) {
            return Map.of("query", q, "source", "Europe PMC", "error", e.getMessage());
        }
    }

    @GetMapping("/research-assistant/health")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER', 'STUDENT')")
    public ResponseEntity<String> aiServiceHealth() {
        try {
            HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(aiServiceUrl + "/health"))
                .timeout(java.time.Duration.ofSeconds(10))
                .GET()
                .build();
            HttpResponse<String> response = AI_HTTP_CLIENT
                .send(request, HttpResponse.BodyHandlers.ofString());
            return ResponseEntity.status(response.statusCode())
                .contentType(MediaType.APPLICATION_JSON)
                .body(response.body());
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .contentType(MediaType.APPLICATION_JSON)
                .body("{\"status\":\"unavailable\",\"llm_configured\":false,\"detail\":\"AI health check interrupted\"}");
        } catch (IOException | IllegalArgumentException error) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .contentType(MediaType.APPLICATION_JSON)
                .body("{\"status\":\"unavailable\",\"llm_configured\":false,\"detail\":\"AI research service is unreachable\"}");
        }
    }

    @PostMapping("/research-assistant/analyze")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER', 'STUDENT')")
    public ResponseEntity<String> analyzePlantResearch(@RequestBody Map<String, Object> request) {
        try {
            HttpRequest.Builder requestBuilder = HttpRequest.newBuilder()
                .uri(URI.create(aiServiceUrl + "/research-assistant/analyze"))
                .timeout(java.time.Duration.ofSeconds(180))
                .header("Content-Type", MediaType.APPLICATION_JSON_VALUE)
                .POST(HttpRequest.BodyPublishers.ofString(JSON_MAPPER.writeValueAsString(request)));
            if (!aiServiceToken.isBlank()) {
                requestBuilder.header("X-EasyCultures-Service-Token", aiServiceToken);
            }
            HttpResponse<String> response = AI_HTTP_CLIENT
                .send(requestBuilder.build(), HttpResponse.BodyHandlers.ofString());
            return ResponseEntity.status(response.statusCode())
                .contentType(MediaType.APPLICATION_JSON)
                .body(response.body());
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .contentType(MediaType.APPLICATION_JSON)
                .body("{\"detail\":\"AI research request was interrupted\"}");
        } catch (IOException | IllegalArgumentException error) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .contentType(MediaType.APPLICATION_JSON)
                .body("{\"detail\":\"AI research service is unavailable at " + aiServiceUrl.replace("\"", "") + "\"}");
        }
    }

    @PostMapping("/experiments")
    @PreAuthorize("hasRole('RESEARCHER')")
    public Experiment createExperiment(@Valid @RequestBody ExperimentRequest request) {
        Experiment experiment = new Experiment();
        experiment.setSpecies(request.species());
        experiment.setExplant(request.explant());
        experiment.setFormulationId(request.formulationId());
        experiment.setExplantsTested(request.explantsTested());
        experiment.setSuccessfulExplants(request.successfulExplants());
        experiment.setMultiplicationRate(request.multiplicationRate());
        experiment.setRootingPercentage(request.rootingPercentage());
        experiment.setObservations(request.observations());
        experiment.setExperimentDate(request.experimentDate() == null || request.experimentDate().isBlank()
            ? LocalDate.now() : LocalDate.parse(request.experimentDate()));
        return experiments.save(experiment);
    }

    @GetMapping("/experiments")
    @PreAuthorize("hasAnyRole('RESEARCHER', 'REVIEWER')")
    public List<Experiment> getExperiments() {
        return experiments.findAll();
    }
}
