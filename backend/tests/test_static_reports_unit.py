from app.services.static_reports import (
    STATIC_REPORT_ROLES,
    get_static_report,
    is_static_role,
    to_storage_payload,
)


def test_python_developer_normalisation():
    assert is_static_role("Python Developer")
    assert is_static_role("python developer")
    assert is_static_role("  PYTHON   developer  ")
    assert is_static_role("Python\tDeveloper")


def test_frontend_developer_normalisation():
    assert is_static_role("Frontend Developer")
    assert is_static_role("frontend developer")
    assert is_static_role("  Frontend  Developer  ")


def test_unknown_role_is_not_static():
    assert not is_static_role("Backend Engineer")
    assert not is_static_role("Python")
    assert not is_static_role(None)
    assert not is_static_role("")


def test_get_static_report_returns_none_for_unknown():
    assert get_static_report("DevOps Engineer") is None
    assert get_static_report(None) is None


def test_storage_payload_shape():
    rep = get_static_report("Python Developer")
    assert rep is not None
    payload = to_storage_payload(rep)
    assert payload["overallScore"] == rep.overall_score
    assert payload["scores"]["responseAccuracy"] == rep.scores["responseAccuracy"]
    assert "feedbackSummary" in payload
    assert isinstance(payload["strengths"], list)
    assert isinstance(payload["qaReview"], list)


def test_static_report_roles_constant():
    assert "python developer" in STATIC_REPORT_ROLES
    assert "frontend developer" in STATIC_REPORT_ROLES
    assert len(STATIC_REPORT_ROLES) == 2
