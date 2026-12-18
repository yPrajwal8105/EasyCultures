package com.easycultures.repository;

import com.easycultures.model.ResearchReviewEvent;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface ResearchReviewEventRepository extends JpaRepository<ResearchReviewEvent, Long> {
    List<ResearchReviewEvent> findByProjectIdOrderByOccurredAtDesc(Long projectId);
}
