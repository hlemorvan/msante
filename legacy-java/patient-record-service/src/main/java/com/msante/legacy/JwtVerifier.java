package com.msante.legacy;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;

/**
 * Real signature verification against the same HS256 secret the gateway
 * uses (see gateway/app/auth.py) — this legacy service does not get a
 * bypass on the tenant boundary just because it predates the rest of the
 * stack. Deliberately minimal: no issuer/expiry policy beyond what jjwt
 * checks by default, no JWKS — the gateway already owns full mock-OIDC
 * semantics, this only needs to agree with it on signature + tenant_id.
 */
@Component
public class JwtVerifier {

    private final SecretKey key;

    public JwtVerifier(@Value("${jwt.secret}") String secret) {
        this.key = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
    }

    /** Verifies the bearer token's signature and returns its tenant_id claim. */
    public String verifyAndExtractTenantId(String authorizationHeader) {
        if (authorizationHeader == null || !authorizationHeader.startsWith("Bearer ")) {
            throw new JwtVerificationException("missing bearer token");
        }
        String token = authorizationHeader.substring("Bearer ".length());

        Claims claims;
        try {
            claims = Jwts.parser()
                    .verifyWith(key)
                    .build()
                    .parseSignedClaims(token)
                    .getPayload();
        } catch (JwtException e) {
            throw new JwtVerificationException("invalid token: " + e.getMessage());
        }

        String tenantId = claims.get("tenant_id", String.class);
        if (tenantId == null || tenantId.isBlank()) {
            throw new JwtVerificationException("token missing tenant_id claim");
        }
        return tenantId;
    }
}
