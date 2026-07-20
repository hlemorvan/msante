package com.msante.legacy;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
@RequestMapping("/patients")
public class PatientRecordController {

    private final JwtVerifier jwtVerifier;
    private final Map<String, PatientSummary> patients;

    public PatientRecordController(JwtVerifier jwtVerifier) {
        this.jwtVerifier = jwtVerifier;
        this.patients = DemoPatients.load();
    }

    @GetMapping("/{id}/summary")
    public ResponseEntity<PatientSummary> getSummary(
            @PathVariable String id,
            @RequestHeader(value = "Authorization", required = false) String authorization) {

        // Same principle as the rest of the stack: verify the signature and
        // require a tenant_id claim. No tenant-scoped filtering of the demo
        // data itself -- that would be more code than this prototype needs
        // to demonstrate the security boundary.
        jwtVerifier.verifyAndExtractTenantId(authorization);

        PatientSummary summary = patients.get(id);
        if (summary == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(summary);
    }

    @ExceptionHandler(JwtVerificationException.class)
    public ResponseEntity<String> handleAuthError(JwtVerificationException ex) {
        return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(ex.getMessage());
    }
}
