package com.easycultures.security;

import com.easycultures.model.WorkspaceAccount;
import com.easycultures.repository.WorkspaceAccountRepository;
import org.springframework.security.core.userdetails.User;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.stereotype.Service;

@Service
public class WorkspaceUserDetailsService implements UserDetailsService {
    private final WorkspaceAccountRepository accounts;

    public WorkspaceUserDetailsService(WorkspaceAccountRepository accounts) {
        this.accounts = accounts;
    }

    @Override
    public UserDetails loadUserByUsername(String username) throws UsernameNotFoundException {
        WorkspaceAccount account = accounts.findById(username.toLowerCase()).orElseThrow(
            () -> new UsernameNotFoundException("Account not found")
        );
        return User.withUsername(account.getUsername())
            .password(account.getPasswordHash())
            .roles(account.getRole())
            .disabled(!"ACTIVE".equals(account.getStatus()))
            .build();
    }
}
