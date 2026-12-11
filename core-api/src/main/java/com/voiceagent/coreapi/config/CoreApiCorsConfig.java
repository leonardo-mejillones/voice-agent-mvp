package com.voiceagent.coreapi.config;

import java.util.List;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;
import org.springframework.web.filter.CorsFilter;

@Configuration
public class CoreApiCorsConfig {

    @Value("${core.api.cors-origins:http://localhost:8000,http://127.0.0.1:8000}")
    private String corsOrigins;

    @Bean
    public CorsFilter corsFilter() {
        CorsConfiguration config = new CorsConfiguration();
        List<String> origins = List.of(corsOrigins.split(",")).stream()
                .map(String::trim)
                .filter(s -> !s.isEmpty())
                .filter(s -> !s.equals("*")) // no wildcard with credentials
                .toList();
        config.setAllowedOrigins(origins);
        config.setAllowedMethods(List.of("GET", "OPTIONS"));
        config.setAllowedHeaders(List.of("Authorization", "Content-Type", "X-Core-Api-Key"));
        config.setAllowCredentials(true);
        config.setMaxAge(600L);

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/**", config);
        source.registerCorsConfiguration("/health", config);
        return new CorsFilter(source);
    }
}
