from packages.quality.security_scanner import scan_path, scan_text


def test_detects_aws_key_and_private_key(tmp_path):
    f = tmp_path / "config.py"
    f.write_text('AWS = "AKIAIOSFODNN7EXAMPLE"\nBEGIN = "-----BEGIN RSA PRIVATE KEY-----"\n')
    result = scan_path(str(tmp_path))
    rules = {x["rule"] for x in result["findings"]}
    assert "SEC002" in rules and "SEC001" in rules
    assert result["counts"]["critical"] >= 2
    assert result["passed"] is False


def test_detects_sql_injection_and_eval():
    assert {f.rule for f in scan_text('cursor.execute(f"SELECT * FROM users WHERE id={uid}")', "a.py")} >= {"SEC101"}
    assert {f.rule for f in scan_text("eval(user_input)", "a.py")} >= {"SEC103"}


def test_secrets_are_redacted():
    findings = scan_text('password = "supersecretvalue"', "a.py")
    assert findings and "supersecretvalue" not in findings[0].evidence


def test_clean_code_scores_high(tmp_path):
    (tmp_path / "ok.py").write_text("def add(a, b):\n    return a + b\n")
    result = scan_path(str(tmp_path))
    assert result["score"] == 100 and result["grade"] == "A" and result["passed"]


def test_dependency_directories_are_not_scanned(tmp_path):
    venv = tmp_path / ".devmind-venv" / "lib" / "site-packages"
    venv.mkdir(parents=True)
    (venv / "vendor.py").write_text('subprocess.run(cmd, shell=True)\n')
    (tmp_path / "app.py").write_text("print('ok')\n")
    result = scan_path(str(tmp_path))
    assert result["findings"] == [] and result["score"] == 100
