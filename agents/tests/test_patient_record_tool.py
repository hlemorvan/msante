import httpx

from app.tools.patient_record import extract_patient_id, make_get_patient_summary_tool


def test_extracts_patient_id_when_mentioned():
    assert extract_patient_id("Patient p2: chest pain since this morning.") == "p2"


def test_extraction_is_case_insensitive_and_tolerates_punctuation():
    assert extract_patient_id("PATIENT: P3, fever since yesterday") == "p3"


def test_falls_back_to_default_when_no_patient_mentioned():
    assert extract_patient_id("Severe abdominal pain for 2 hours.") == "p1"
    assert extract_patient_id("Persistent cough.", default="p1") == "p1"


class FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self) -> None:
        pass


def test_get_patient_summary_calls_the_legacy_service_with_the_bound_token(monkeypatch):
    captured = {}

    def fake_get(url, headers=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        return FakeResponse('{"patientId": "p2", "allergies": ["Aspirin allergy"]}')

    monkeypatch.setattr(httpx, "get", fake_get)

    tool = make_get_patient_summary_tool(token="fake-session-token")
    result = tool.invoke({"patient_id": "p2"})

    assert "Aspirin allergy" in result
    assert captured["url"].endswith("/patients/p2/summary")
    assert captured["headers"]["Authorization"] == "Bearer fake-session-token"
