package com.msante.legacy;

import java.util.List;

public record PatientSummary(
        String patientId,
        String name,
        int age,
        List<String> allergies,
        List<String> currentTreatments,
        Vitals latestVitals
) {
}
