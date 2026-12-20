from packages.quality.test_runner import parse_output, parse_pytest


PYTEST_OUT = """
tests/test_math.py ..F                                              [100%]

=================================== FAILURES ===================================
_____________________________ test_divide_by_zero ______________________________

    def test_divide_by_zero():
>       assert 1 / 0 == 1
E       ZeroDivisionError: division by zero

tests/test_math.py:5: ZeroDivisionError
=========================== short test summary info ============================
1 failed, 2 passed in 0.03s
"""


def test_parse_pytest_counts_and_failure():
    parsed = parse_pytest(PYTEST_OUT)
    assert parsed["passed"] == 2 and parsed["failed"] == 1
    assert parsed["failures"][0]["test"] == "test_divide_by_zero"
    assert "ZeroDivisionError" in parsed["failures"][0]["message"]
    assert parsed["failures"][0]["location"] == "tests/test_math.py:5"


def test_collection_error_is_reported():
    parsed = parse_output("ERROR collecting tests/x.py\nModuleNotFoundError: No module named 'app'")
    assert parsed["errors"] >= 1


def test_quiet_progress_line_is_counted():
    parsed = parse_output(".......                                            [100%]\n")
    assert parsed["passed"] == 7
