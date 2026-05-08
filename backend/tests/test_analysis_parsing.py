from app.services.analysis_service import _extract_first_json_object


def test_plain_json():
    assert _extract_first_json_object('{"a":1}') == '{"a":1}'


def test_markdown_fence():
    assert _extract_first_json_object('```json\n{"a":1}\n```') == '{"a":1}'


def test_trailing_garbage():
    out = _extract_first_json_object('{"a":1}\n\nthanks!')
    assert out == '{"a":1}'


def test_nested_braces():
    payload = '{"a": {"b": [1,2,{"c": 3}]}}'
    assert _extract_first_json_object(f"prefix {payload} suffix") == payload
