package com.msante.legacy;

/** Thrown when the Authorization header is missing, the JWT signature is
 * invalid, or the required tenant_id claim is absent. */
public class JwtVerificationException extends RuntimeException {
    public JwtVerificationException(String message) {
        super(message);
    }
}
