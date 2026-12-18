package com.easycultures.security;

import com.easycultures.model.WorkspaceAccount;
import com.easycultures.repository.WorkspaceAccountRepository;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.env.Environment;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Component
public class ReviewerAccountBootstrap implements ApplicationRunner {
    private static final Logger LOGGER = LoggerFactory.getLogger(ReviewerAccountBootstrap.class);

    private final Environment environment;
    private final WorkspaceAccountRepository accounts;
    private final PasswordEncoder passwordEncoder;

    public ReviewerAccountBootstrap(Environment environment, WorkspaceAccountRepository accounts,
                                    PasswordEncoder passwordEncoder) {
        this.environment = environment;
        this.accounts = accounts;
        this.passwordEncoder = passwordEncoder;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        if (environment.getProperty("easycultures.demo-mode", Boolean.class, false)) {
            LOGGER.warn("Reviewer account bootstrap skipped because local demo mode is enabled.");
            return;
        }

        String username = environment.getProperty("EASYCULTURES_REVIEWER_USERNAME", "reviewer").toLowerCase();
        String password = environment.getProperty("EASYCULTURES_REVIEWER_PASSWORD");
        if (password == null || password.length() < 12
            || password.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 72) {
            throw new IllegalStateException("EASYCULTURES_REVIEWER_PASSWORD must be set to a unique password between 12 and 72 UTF-8 bytes");
        }

        WorkspaceAccount account = accounts.findById(username).orElseGet(WorkspaceAccount::new);
        account.setUsername(username);
        account.setPasswordHash(passwordEncoder.encode(password));
        account.setRequestedRole("REVIEWER");
        account.setRole("REVIEWER");
        account.setStatus("ACTIVE");
        account.setEnvironmentProvisioned(true);
        accounts.save(account);

        List<WorkspaceAccount> pendingAccounts = accounts.findByStatusOrderByCreatedAtAsc("PENDING").stream()
            .filter(pending -> List.of("RESEARCHER", "STUDENT").contains(pending.getRequestedRole()))
            .toList();
        pendingAccounts.forEach(pending -> {
            pending.setRole(pending.getRequestedRole());
            pending.setStatus("ACTIVE");
        });
        accounts.saveAll(pendingAccounts);
    }
}
