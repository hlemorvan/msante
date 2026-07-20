package com.msante.legacy;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Static in-memory demo data — no real database, no ORM, on purpose:
 * this service exists to represent the client's legacy application being
 * called as-is, not to be a realistic patient record system. */
public final class DemoPatients {

    private DemoPatients() {
    }

    public static Map<String, PatientSummary> load() {
        Map<String, PatientSummary> patients = new LinkedHashMap<>();

        patients.put("p1", new PatientSummary(
                "p1", "Jean Dupont", 45,
                List.of("No known allergies"),
                List.of("Aspirin 75mg/day"),
                new Vitals("128/82", 37.1, 78)
        ));

        patients.put("p2", new PatientSummary(
                "p2", "Marie Curie", 62,
                List.of("Aspirin allergy", "Sulfonamide allergy"),
                List.of("Levothyroxine 50ug/day"),
                new Vitals("142/90", 38.4, 95)
        ));

        patients.put("p3", new PatientSummary(
                "p3", "Ahmed Benali", 34,
                List.of("No known allergies"),
                List.of(),
                new Vitals("118/76", 36.8, 70)
        ));

        return patients;
    }
}
