# Conventions — legacy-java/patient-record-service/ (Spring Boot)

Apply these rules whenever you touch this module.

## This service simulates an existing legacy system — do not modernize it

Do not add JPA/Hibernate or a real database. Data stays a static
`Map<String, PatientSummary>` (`DemoPatients.load()`). If a task asks for
real persistence here, that task has drifted outside this prototype's
scope — say so instead of pulling in a heavy dependency.

## Adding an endpoint

1. Add the method to `PatientRecordController` (keep a single controller
   as long as there is only one business resource).
2. Call `jwtVerifier.verifyAndExtractTenantId(authorization)` as the first
   line, exactly like `getSummary` — never ship an endpoint without this
   check.
3. Declare the `Authorization` parameter with `required = false` (otherwise
   Spring throws its own 400 before `JwtVerificationException` can produce
   a 401 consistent with the rest of the prototype).
4. Add DTOs as Java `record`s (see `PatientSummary`, `Vitals`), never a
   mutable class with setters.

## JWT compatibility constraint

`jwt.secret` must stay read via
`${JWT_SECRET:dev-mock-oidc-secret-change-me-in-prod}` — same env var name,
same default value as `gateway/app/auth.py::JWT_SECRET`. If you change one,
change the other identically, or signature verification between the two
services breaks silently.

## Tests

This module has no dedicated test suite (a deliberate choice for this
prototype, see CLAUDE.md). If you add a non-trivial endpoint, add at least
one JUnit + `MockMvc` test covering the 401 case (missing/invalid token) —
do not ship a new endpoint with zero proof that JWT verification works.
