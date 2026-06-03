"""Tests for order66.inquisitor — pipeline YAML linter."""

import yaml
from order66.inquisitor import get_schema, validate_pipeline


def _write_yaml(tmp_path, data):
    path = tmp_path / "pipeline.yml"
    with open(path, "w") as f:
        yaml.dump(data, f)
    return str(path)


class TestInquisitorBasics:
    def test_valid_pipeline(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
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
        path = _write_yaml(tmp_path, {"pipeline": {"name": "test"}, "vars": {"x": 1}})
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
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Bad step", "register": "r"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("no recognized module key" in e["message"] for e in errors)

    def test_skill_missing_name(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Bad skill", "skill": {"notname": "oops"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("requires 'name'" in e["message"] for e in errors)

    def test_bash_missing_command(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Bad bash", "bash": {"nocommand": "oops"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("requires 'command'" in e["message"] for e in errors)


class TestTargetValidation:
    def test_invalid_target(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Bad target", "skill": {"name": "t"}, "target": "invalid"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("invalid target" in e["message"] for e in errors)

    def test_valid_targets(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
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
            "pipeline": {"name": "test"},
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
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Jump", "goto": "Nonexistent"}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("not found" in e["message"] for e in errors)


class TestRetryValidation:
    def test_retries_without_until_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "Retry", "skill": {"name": "t"}, "retries": 3}],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("without 'until'" in w["message"] for w in warnings)

    def test_invalid_on_exhausted(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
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
            "pipeline": {"name": "test"},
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
    def test_duplicate_name_errors(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [
                {"name": "Dupe", "message": {"text": "a"}},
                {"name": "Dupe", "message": {"text": "b"}},
            ],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("Duplicate" in e["message"] for e in errors)


class TestStrictMode:
    def test_undefined_var_reference(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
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
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [
                {"name": "s1", "skill": {"name": "t"}, "register": "r1"},
                {"name": "s2", "skill": {"name": "t"}, "when": "{{ r1.x }}"},
            ],
        })
        findings = validate_pipeline(path, strict=True)
        infos = [f for f in findings if f["level"] == "info"]
        assert len(infos) == 0


class TestSchema:
    def test_schema_has_all_modules(self):
        schema = get_schema()
        assert "bash" in schema["modules"]
        assert "skill" in schema["modules"]
        assert "evaluate" in schema["modules"]
        assert "prompt_user" in schema["modules"]
        assert "message" in schema["modules"]
        assert "allow_restart" in schema["modules"]

    def test_schema_module_fields(self):
        schema = get_schema()
        bash = schema["modules"]["bash"]
        assert bash["required"] == ["command"]
        assert bash["default_target"] == "orders"

    def test_schema_has_containers_and_modifiers(self):
        schema = get_schema()
        assert "block" in schema["containers"]
        assert "parallel" in schema["containers"]
        assert "when" in schema["modifiers"]
        assert "register" in schema["modifiers"]
        assert set(schema["targets"]) == {"orders", "orchestrator", "sub_agent", "user"}


class TestGotoCycleDetection:
    def test_unguarded_goto_cycle_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [
                {"name": "A", "skill": {"name": "t"}, "register": "r"},
                {"name": "Loop", "goto": "A"},
            ],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("goto cycle" in w["message"] and "unguarded" in w["message"] for w in warnings)

    def test_guarded_goto_cycle_info(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [
                {"name": "A", "skill": {"name": "t"}, "register": "r"},
                {"name": "Loop", "when": "{{ r.retry }}", "goto": "A"},
                {"name": "After", "message": {"text": "done"}},
            ],
        })
        findings = validate_pipeline(path)
        infos = [f for f in findings if f["level"] == "info"]
        assert any("goto cycle" in i["message"] and "guarded" in i["message"] for i in infos)


class TestStaleUntilDetection:
    def test_stale_until_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "Fix",
                "skill": {"name": "fixer"},
                "register": "fixed",
                "retries": 3,
                "until": "{{ other_var.ok }}",
            }],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("may never change" in w["message"] for w in warnings)

    def test_self_registered_until_no_warn(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "Retry",
                "skill": {"name": "checker"},
                "register": "r",
                "retries": 3,
                "until": "{{ r.success }}",
            }],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert not any("may never change" in w["message"] for w in warnings)


class TestPipelineKeyValidation:
    def test_missing_pipeline_key_errors(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "vars": {},
            "steps": [{"name": "s1", "message": {"text": "hi"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("'pipeline' key" in e["message"] for e in errors)

    def test_pipeline_key_not_dict_errors(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": "not-a-dict",
            "vars": {},
            "steps": [{"name": "s1", "message": {"text": "hi"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("must be a mapping" in e["message"] for e in errors)

    def test_pipeline_key_present_no_error(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{"name": "s1", "message": {"text": "hi"}}],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0


class TestNegotiationsValidation:
    def test_valid_negotiations_step(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"system": "advisor", "goal": "decide"},
            }],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0

    def test_negotiations_missing_system(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"goal": "decide"},
            }],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("system" in e["message"] for e in errors)

    def test_negotiations_missing_goal(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"system": "advisor"},
            }],
        })
        findings = validate_pipeline(path)
        errors = [f for f in findings if f["level"] == "error"]
        assert any("goal" in e["message"] for e in errors)

    def test_negotiations_in_schema(self):
        schema = get_schema()
        assert "negotiations" in schema["modules"]
        assert schema["modules"]["negotiations"]["default_target"] == "user"
        assert "system" in schema["modules"]["negotiations"]["required"]
        assert "goal" in schema["modules"]["negotiations"]["required"]

    def test_negotiations_non_user_target_warns(self, tmp_path):
        path = _write_yaml(tmp_path, {
            "pipeline": {"name": "test"},
            "vars": {},
            "steps": [{
                "name": "discuss",
                "negotiations": {"system": "advisor", "goal": "decide"},
                "target": "orchestrator",
            }],
        })
        findings = validate_pipeline(path)
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("always user-facing" in w["message"] for w in warnings)
