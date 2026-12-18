package com.easycultures.repository;

import com.easycultures.model.PlantResearchProject;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface PlantResearchProjectRepository extends JpaRepository<PlantResearchProject, Long> {
    List<PlantResearchProject> findByOwnerUsername(String ownerUsername, Sort sort);
    List<PlantResearchProject> findByApprovalStatus(String approvalStatus, Sort sort);
}
