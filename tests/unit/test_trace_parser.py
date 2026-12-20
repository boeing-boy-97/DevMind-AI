from packages.quality.trace_parser import parse_trace

TRACE = '''Traceback (most recent call last):
  File "/usr/lib/python3.11/site-packages/lib.py", line 9, in helper
    return 1
  File "/app/service.py", line 42, in run
    x = 1 / 0
ZeroDivisionError: division by zero
'''


def test_suspect_skips_site_packages():
    parsed = parse_trace(TRACE)
    assert parsed["error_type"] == "ZeroDivisionError"
    assert parsed["suspect_file"] == "/app/service.py"
    assert parsed["suspect_line"] == 42


def test_assertion_detection():
    parsed = parse_trace("assert 3 == 4\nAssertionError: expected 3 got 4")
    assert parsed["is_assertion"] is True
