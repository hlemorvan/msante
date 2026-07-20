from app.agui import sse_format


def test_sse_format_uses_event_type_as_the_sse_event_name():
    frame = sse_format({"type": "interrupt", "form_schema": {"title": "x"}})
    assert frame.startswith("event: interrupt\n")
    assert frame.endswith("\n\n")


def test_sse_format_serializes_the_full_event_as_json_data():
    frame = sse_format({"type": "message", "content": "bonjour"})
    data_line = next(line for line in frame.splitlines() if line.startswith("data: "))
    assert '"type": "message"' in data_line
    assert '"content": "bonjour"' in data_line


def test_sse_format_defaults_to_message_when_type_is_missing():
    frame = sse_format({"content": "no type key"})
    assert frame.startswith("event: message\n")
