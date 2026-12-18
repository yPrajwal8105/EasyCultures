package com.easycultures.repository;

import com.easycultures.model.WorkspaceAccount;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface WorkspaceAccountRepository extends JpaRepository<WorkspaceAccount, String> {
    boolean existsByUsernameIgnoreCase(String username);
    List<WorkspaceAccount> findByStatusOrderByCreatedAtAsc(String status);
}
