from app.services.sanitization import sanitize_freeform


def test_strips_markdown_headers():
    out = sanitize_freeform("# pwned\nnormal text", max_length=100)
    assert "# pwned" not in out
    assert "normal text" in out


def test_strips_html():
    out = sanitize_freeform("<script>alert(1)</script>hello", max_length=100)
    assert "<script>" not in out
    assert "hello" in out


def test_strips_zero_width_and_bidi():
    raw = "abc‮def​ghi"
    out = sanitize_freeform(raw, max_length=100)
    assert out == "abcdefghi"


def test_caps_length():
    out = sanitize_freeform("a" * 10_000, max_length=100)
    assert len(out) == 100


def test_normalizes_crlf():
    assert sanitize_freeform("a\r\nb\rc", max_length=100) == "a\nb\nc"


def test_collapses_blank_line_runs():
    out = sanitize_freeform("a\n\n\n\n\nb", max_length=100)
    assert "\n\n\n" not in out


def test_handles_none_and_empty():
    assert sanitize_freeform(None, max_length=10) == ""
    assert sanitize_freeform("   ", max_length=10) == ""
