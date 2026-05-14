"""Tests for order66.padawan — pipeline YAML linter."""

import yaml
from order66.padawan import validate_pipeline


def _write_yaml(tmp_path, data):
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(data, f)
    return str(path)


class TestPadawanBasics:
    def test_valid_pipeline(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {"x": 1},
            "steps": [
                {"name": "Step 1", "skill": {"name": "test-skill"}, "register": "r1"},
                {"name": "Step 2", "message": {"text": "done"}},
            ],
        })
        findings = validate_pipeline(path)
        assert not any(f["level"] == "error" for f in findings)

    def test_missing_file(self):
        findings = validate_pipeline("/nonexistent.yml")
        assert len(findings) == 1
        assert findings[0]["level"] == "error"
        assert "not found" in findings[0]["message"]

    def test_missing_steps_key(self, tmp_path):
        path = _write_yaml(tmp_path, {"vars": {"x": 1}})
        findings = validate_pipeline(path)
        assert any("'steps' key" in f["message"] for f in findings)

    def test_invalid_yaml(self, tmp_path):
        bad = tmp_path / "bad.yml"
        with open(bad, "w") as f:
            f.write(":\n  :\n    - [invalid")
        findings = validate_pipeline(str(bad))
        assert any(f["level"] == "error" for f in findings)


class TestModuleValidation:
    def test_no_module_key(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Bad step", "register": "r"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("no recognized module key" in e["message"] for e in errors)

    def test_skill_missing_name(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Bad skill", "skill": {"notname": "oops"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("requires 'name'" in e["message"] for e in errors)

    def test_bash_missing_command(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Bad bash", "bash": {"nocommand": "oops"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("requires 'command'" in e["message"] for e in errors)


class TestTargetValidation:
    def test_invalid_target(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Bad target", "skill": {"name": "t"}, "target": "invalid"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("invalid target" in e["message"] for e in errors)

    def test_valid_targets(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "target": "orchestrator"},
                {"name": "s2", "skill": {"name": "t"}, "target": "sub_agent"},
                {"name": "s3", "bash": {"command": "echo hi"}, "target": "orders"},
                {"name": "s4", "prompt_user": {"message": "hi"}, "target": "user"},
            ],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0


class TestGotoValidation:
    def test_valid_goto(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [
                {"name": "Target", "skill": {"name": "t"}, "register": "r"},
                {"name": "Jump", "when": "{{ r.x }}", "goto": "Target"},
            ],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0

    def test_invalid_goto(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Jump", "goto": "Nonexistent"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("not found" in e["message"] for e in errors)


class TestRetryValidation:
    def test_retries_without_until_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "Retry", "skill": {"name": "t"}, "retries": 3}],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("without 'until'" in w["message"] for w in warnings)

    def test_invalid_on_exhausted(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{
                "name": "Retry", "skill": {"name": "t"},
                "retries": 3, "until": "{{ r.ok }}",
                "on_retries_exhausted": "explode",
            }],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("on_retries_exhausted" in e["message"] for e in errors)


class TestBlockValidation:
    def test_valid_block(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{
                "block": [{"name": "b1", "skill": {"name": "t"}}],
                "rescue": [{"name": "r1", "skill": {"name": "t"}}],
                "always": [{"name": "a1", "bash": {"command": "echo done"}}],
            }],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0


class TestDuplicateNames:
    def test_duplicate_name_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [
                {"name": "Dupe", "message": {"text": "a"}},
                {"name": "Dupe", "message": {"text": "b"}},
            ],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("Duplicate" in w["message"] for w in warnings)


class TestStrictMode:
    def test_undefined_var_reference(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "when": "{{ undefined_var.x }}"},
            ],
        })
        findings = validate_pipeline(path, strict=True)
        infos = [f for f in findings if f["level"] == "info"]
        assert any("undefined_var" in i["message"] for i in infos)

    def test_defined_var_no_warning(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "register": "r1"},
                {"name": "s2", "skill": {"name": "t"}, "when": "{{ r1.x }}"},
            ],
        })
        findings = validate_pipeline(path, strict=True)
        infos = [f for f in findings if f["level"] == "info"]
        assert len(infos) == 0
