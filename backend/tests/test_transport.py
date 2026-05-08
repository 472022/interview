import json

from app.agent.transport import parse_config, parse_control


def test_parse_config_happy():
    raw = json.dumps({
        "type": "INTERVIEW_CONFIG",
        "interviewId": "abc",
        "language": "English",
        "roleTitle": "SWE",
        "jobDescription": "Build things.",
    }).encode()
    p = parse_config(raw)
    assert p is not None
    assert p.interview_id == "abc"
    assert p.role_title == "SWE"


def test_parse_config_rejects_garbage():
    assert parse_config(b"not-json") is None
    assert parse_config(b'{"type":"WRONG"}') is None


def test_parse_control():
    p = parse_control(json.dumps({"type": "CAMERA_STATUS", "enabled": False}).encode())
    assert p is not None
    assert p.enabled is False
