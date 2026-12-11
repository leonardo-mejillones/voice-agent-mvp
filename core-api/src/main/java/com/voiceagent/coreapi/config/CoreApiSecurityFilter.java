package com.voiceagent.coreapi.config;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 1)
public class CoreApiSecurityFilter extends OncePerRequestFilter {

    @Value("${core.api.auth-token:}")
    private String authToken;

    @Value("${core.api.require-auth:true}")
    private boolean requireAuth;

    @Value("${core.api.rate-limit-per-minute:120}")
    private int rateLimitPerMinute;

    @Value("${core.api.max-request-bytes:1048576}")
    private long maxRequestBytes;

    private final Map<String, Deque<Long>> windows = new ConcurrentHashMap<>();

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {

        addSecurityHeaders(response);

        if ("OPTIONS".equalsIgnoreCase(request.getMethod())) {
            filterChain.doFilter(request, response);
            return;
        }

        if (request.getContentLengthLong() > maxRequestBytes) {
            reject(response, 413, "Request too large");
            return;
        }

        String path = request.getRequestURI();
        boolean publicHealth = "GET".equalsIgnoreCase(request.getMethod()) && "/health".equals(path);
        if (!publicHealth && requireAuth && !authenticated(request)) {
            response.setHeader("WWW-Authenticate", "Bearer");
            reject(response, 401, "Unauthorized");
            return;
        }

        if (!publicHealth && !rateLimitOk(key(request))) {
            response.setHeader("Retry-After", "60");
            reject(response, 429, "Too many requests");
            return;
        }

        filterChain.doFilter(request, response);
    }

    private boolean authenticated(HttpServletRequest request) {
        String expected = authToken == null ? "" : authToken.trim();
        if (expected.isEmpty()) {
            return false; // secure by default; /health remains public
        }
        String provided = request.getHeader("X-Core-Api-Key");
        if (provided == null || provided.isBlank()) {
            String auth = request.getHeader("Authorization");
            if (auth != null && auth.regionMatches(true, 0, "Bearer ", 0, 7)) {
                provided = auth.substring(7).trim();
            }
        }
        return provided != null && constantTimeEquals(provided.trim(), expected);
    }

    private boolean constantTimeEquals(String a, String b) {
        return MessageDigest.isEqual(a.getBytes(StandardCharsets.UTF_8), b.getBytes(StandardCharsets.UTF_8));
    }

    private boolean rateLimitOk(String key) {
        long now = System.nanoTime();
        long window = Duration.ofMinutes(1).toNanos();
        int limit = Math.max(1, rateLimitPerMinute);
        Deque<Long> q = windows.computeIfAbsent(key, k -> new ArrayDeque<>());
        synchronized (q) {
            while (!q.isEmpty() && now - q.peekFirst() > window) {
                q.pollFirst();
            }
            if (q.size() >= limit) {
                return false;
            }
            q.addLast(now);
        }
        if (windows.size() > 10_000) {
            windows.clear();
        }
        return true;
    }

    private String key(HttpServletRequest request) {
        String token = request.getHeader("X-Core-Api-Key");
        String tokenPart = token == null ? "" : "token:" + token;
        // Do not trust client-supplied X-Forwarded-For. Use socket remote address.
        return tokenPart + "|" + request.getRemoteAddr() + "|" + request.getMethod() + "|" + request.getRequestURI();
    }

    private void addSecurityHeaders(HttpServletResponse response) {
        response.setHeader("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'");
        response.setHeader("X-Content-Type-Options", "nosniff");
        response.setHeader("X-Frame-Options", "DENY");
        response.setHeader("Referrer-Policy", "no-referrer");
        response.setHeader("Permissions-Policy", "camera=(), geolocation=(), microphone=(), payment=(), usb=()");
        response.setHeader("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
        response.setHeader("Cache-Control", "no-store");
        response.setHeader("Pragma", "no-cache");
        response.setHeader("Cross-Origin-Opener-Policy", "same-origin");
        response.setHeader("Cross-Origin-Resource-Policy", "same-origin");
        response.setHeader("X-XSS-Protection", "0");
    }

    private void reject(HttpServletResponse response, int status, String message) throws IOException {
        response.setStatus(status);
        response.setContentType("application/json");
        response.getWriter().write("{\"error\":\"" + message + "\"}");
    }
}
