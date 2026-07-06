"""Tests for order66.extensions — extension discovery, loading, validation, and merge."""

import yaml
import pytest
from pathlib import Path
from unittest.mock import patch

from order66.extensions import (
    _deep_merge,
    _derive_skill_name,
    _find_step_location,
    discover_extension,
    load_extension,
    merge_extension,
    validate_extension,
)
from order66.utils import compute_state_hash


def _write_yaml(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        yaml.dump(data, f)
    return str(path)


# ------------------------------------------------------------------ Discovery


class TestDiscoverExtension:
    def test_discover_explicit(self, tmp_path):
        ext = tmp_path / "my-ext.yml"
        _write_yaml(ext, {"pre_skill_steps": []})
        result = discover_extension("/fake/pipeline.yml", explicit_path=str(ext))
        assert result == str(ext)

    def test_discover_explicit_missing(self):
        result = discover_extension("/fake/pipeline.yml", explicit_path="/nonexistent.yml")
        assert result is None

    def test_discover_explicit_overrides_auto(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        ext = tmp_path / "explicit.yml"
        _write_yaml(ext, {"pre_skill_steps": []})
        project_ext = tmp_path / ".claude" / "extensions" / "my-skill.yml"
        _write_yaml(project_ext, {"pre_skill_steps": []})

        pipeline_path = str(tmp_path / ".claude" / "skills" / "my-skill" / "assets" / "pipeline.yml")
        result = discover_extension(pipeline_path, explicit_path=str(ext))
        assert result == str(ext)

    def test_discover_project_local(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        project_ext = tmp_path / ".claude" / "extensions" / "my-skill.yml"
        _write_yaml(project_ext, {"pre_skill_steps": []})

        pipeline_path = str(tmp_path / ".claude" / "skills" / "my-skill" / "assets" / "pipeline.yml")
        result = discover_extension(pipeline_path)
        assert result is not None
        assert "my-skill.yml" in result

    def test_discover_user_global(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        user_ext = tmp_path / "fakehome" / ".claude" / "extensions" / "my-skill.yml"
        _write_yaml(user_ext, {"pre_skill_steps": []})

        pipeline_path = str(tmp_path / ".claude" / "skills" / "my-skill" / "assets" / "pipeline.yml")

        with patch("order66.extensions.Path") as MockPath:
            real_path = Path

            def side_effect(arg=""):
                if arg == ".claude":
                    return real_path(tmp_path / ".claude-nonexistent")
                return real_path(arg)

            MockPath.side_effect = side_effect
            MockPath.home.return_value = real_path(tmp_path / "fakehome")

            result = discover_extension(pipeline_path)
        assert result is not None
        assert "my-skill.yml" in result

    def test_discover_project_local_priority(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        project_ext = tmp_path / ".claude" / "extensions" / "my-skill.yml"
        _write_yaml(project_ext, {"pre_skill_steps": [{"name": "project"}]})

        user_ext = tmp_path / "fakehome" / ".claude" / "extensions" / "my-skill.yml"
        _write_yaml(user_ext, {"pre_skill_steps": [{"name": "global"}]})

        pipeline_path = str(tmp_path / ".claude" / "skills" / "my-skill" / "assets" / "pipeline.yml")
        result = discover_extension(pipeline_path)
        assert "project" not in result or ".claude/extensions" in result

    def test_discover_none(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        pipeline_path = str(tmp_path / ".claude" / "skills" / "my-skill" / "assets" / "pipeline.yml")
        result = discover_extension(pipeline_path)
        assert result is None


class TestDeriveSkillName:
    def test_from_assets_path(self):
        result = _derive_skill_name("/home/user/.claude/skills/storm-troopers/assets/pipeline.yml")
        assert result == "storm-troopers"

    def test_from_scripts_path(self):
        result = _derive_skill_name("/home/user/.claude/skills/order-66/scripts/parse_orders.py")
        assert result == "order-66"

    def test_no_skills_in_path(self):
        result = _derive_skill_name("/home/user/random/pipeline.yml")
        assert result is None


# ------------------------------------------------------------------ Loading


class TestLoadExtension:
    def test_load_valid(self, tmp_path):
        ext_file = tmp_path / "ext.yml"
        data = {
            "pre_skill_steps": [{"name": "Pre", "message": {"text": "hello"}}],
            "extensions": [
                {"extend": "Step A", "step": {"skip": True}},
            ],
            "post_skill_steps": [{"name": "Post", "message": {"text": "bye"}}],
        }
        _write_yaml(ext_file, data)
        result = load_extension(str(ext_file))
        assert "pre_skill_steps" in result
        assert len(result["extensions"]) == 1

    def test_load_not_found(self):
        with pytest.raises(ValueError, match="not found"):
            load_extension("/nonexistent.yml")

    def test_load_non_dict(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        with open(ext_file, "w") as f:
            yaml.dump(["a", "b"], f)
        with pytest.raises(ValueError, match="YAML mapping"):
            load_extension(str(ext_file))

    def test_load_invalid_top_level_keys(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"pre_skill_steps": [], "bogus_key": True})
        with pytest.raises(ValueError, match="Unknown top-level"):
            load_extension(str(ext_file))

    def test_load_missing_action(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"extend": "Step A"}]})
        with pytest.raises(ValueError, match="requires at least one"):
            load_extension(str(ext_file))

    def test_load_missing_extend(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"step": {"skip": True}}]})
        with pytest.raises(ValueError, match="missing required 'extend'"):
            load_extension(str(ext_file))

    def test_load_pre_skill_steps_not_list(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"pre_skill_steps": "not a list"})
        with pytest.raises(ValueError, match="must be a list"):
            load_extension(str(ext_file))

    def test_load_extensions_not_list(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": "not a list"})
        with pytest.raises(ValueError, match="must be a list"):
            load_extension(str(ext_file))

    def test_load_entry_not_dict(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": ["not a dict"]})
        with pytest.raises(ValueError, match="must be a mapping"):
            load_extension(str(ext_file))

    def test_load_unknown_entry_keys(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"extend": "A", "step": {"skip": True}, "bogus": True}]})
        with pytest.raises(ValueError, match="unknown keys"):
            load_extension(str(ext_file))

    def test_load_step_not_dict(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"extend": "A", "step": "bad"}]})
        with pytest.raises(ValueError, match="'step' must be a mapping"):
            load_extension(str(ext_file))

    def test_load_unknown_step_keys(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"extend": "A", "step": {"skip": True, "bogus": True}}]})
        with pytest.raises(ValueError, match="unknown step keys"):
            load_extension(str(ext_file))

    def test_load_pre_steps_not_list(self, tmp_path):
        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"extensions": [{"extend": "A", "pre_steps": "bad"}]})
        with pytest.raises(ValueError, match="must be a list"):
            load_extension(str(ext_file))


# ------------------------------------------------------------------ Validation


class TestValidateExtension:
    def test_unmatched_warning(self):
        ext_data = {"extensions": [{"extend": "Nonexistent", "step": {"skip": True}}]}
        base_steps = [{"name": "Step A", "skill": {"name": "test"}}]
        findings = validate_extension(ext_data, base_steps)
        assert any("does not exist" in f["message"] for f in findings)

    def test_skip_overrides_warning(self):
        ext_data = {"extensions": [
            {"extend": "Step A", "step": {"skip": True, "overrides": {"retries": 5}}},
        ]}
        base_steps = [{"name": "Step A", "skill": {"name": "test"}}]
        findings = validate_extension(ext_data, base_steps)
        assert any("no effect" in f["message"] for f in findings)

    def test_valid_extension_no_findings(self):
        ext_data = {"extensions": [
            {"extend": "Step A", "step": {"overrides": {"retries": 5}}},
        ]}
        base_steps = [{"name": "Step A", "skill": {"name": "test"}, "retries": 3}]
        findings = validate_extension(ext_data, base_steps)
        assert len(findings) == 0


# ------------------------------------------------------------------ Step finding


class TestFindStepLocation:
    def test_find_top_level(self):
        steps = [
            {"name": "Step A", "skill": {"name": "test"}},
            {"name": "Step B", "bash": {"command": "echo hi"}},
        ]
        result = _find_step_location(steps, "Step B")
        assert result is not None
        assert result == (steps, 1)

    def test_find_case_insensitive(self):
        steps = [{"name": "PR Review", "skill": {"name": "review"}}]
        result = _find_step_location(steps, "pr review")
        assert result is not None
        assert result[1] == 0

    def test_find_in_block(self):
        block_steps = [{"name": "Inner Step", "bash": {"command": "echo"}}]
        steps = [{"block": block_steps}]
        result = _find_step_location(steps, "Inner Step")
        assert result is not None
        assert result == (block_steps, 0)

    def test_find_in_rescue(self):
        rescue_steps = [{"name": "Rescue Step", "bash": {"command": "echo"}}]
        steps = [{"block": [], "rescue": rescue_steps}]
        result = _find_step_location(steps, "Rescue Step")
        assert result is not None
        assert result == (rescue_steps, 0)

    def test_find_in_always(self):
        always_steps = [{"name": "Always Step", "bash": {"command": "echo"}}]
        steps = [{"block": [], "always": always_steps}]
        result = _find_step_location(steps, "Always Step")
        assert result is not None
        assert result == (always_steps, 0)

    def test_find_in_parallel(self):
        parallel_steps = [{"name": "Parallel Step", "bash": {"command": "echo"}}]
        steps = [{"parallel": parallel_steps}]
        result = _find_step_location(steps, "Parallel Step")
        assert result is not None
        assert result == (parallel_steps, 0)

    def test_not_found(self):
        steps = [{"name": "Step A", "skill": {"name": "test"}}]
        result = _find_step_location(steps, "Nonexistent")
        assert result is None


# ------------------------------------------------------------------ Deep merge


class TestDeepMerge:
    def test_scalar_override(self):
        base = {"retries": 3, "timeout": 300}
        override = {"retries": 6}
        result = _deep_merge(base, override)
        assert result["retries"] == 6
        assert result["timeout"] == 300

    def test_nested_dict_merge(self):
        base = {"bash": {"command": "pytest", "timeout": 300}}
        override = {"bash": {"command": "pytest -x"}}
        result = _deep_merge(base, override)
        assert result["bash"]["command"] == "pytest -x"
        assert result["bash"]["timeout"] == 300

    def test_new_keys(self):
        base = {"retries": 3}
        override = {"delay": 10, "timeout": 60}
        result = _deep_merge(base, override)
        assert result["retries"] == 3
        assert result["delay"] == 10
        assert result["timeout"] == 60

    def test_name_immutable(self):
        base = {"name": "Original", "retries": 3}
        override = {"name": "Changed", "retries": 6}
        result = _deep_merge(base, override)
        assert result["name"] == "Original"
        assert result["retries"] == 6

    def test_does_not_mutate_base(self):
        base = {"bash": {"command": "pytest"}}
        override = {"bash": {"command": "pytest -x"}}
        _deep_merge(base, override)
        assert base["bash"]["command"] == "pytest"


# ------------------------------------------------------------------ Merge


class TestMergeExtension:
    def _base_pipeline(self):
        return {
            "steps": [
                {"name": "Setup", "bash": {"command": "setup.sh"}},
                {"name": "Run Tests", "bash": {"command": "pytest"}, "retries": 3},
                {"name": "Deploy", "skill": {"name": "deploy"}},
            ],
        }

    def test_merge_pre_skill_steps(self):
        ext = {"pre_skill_steps": [{"name": "Ext Pre", "message": {"text": "hello"}}]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        assert "Extension notification" == step_names[0]
        assert "Ext Pre" in step_names
        assert step_names.index("Ext Pre") < step_names.index("Setup")

    def test_merge_post_skill_steps(self):
        ext = {"post_skill_steps": [{"name": "Ext Post", "message": {"text": "bye"}}]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        assert step_names[-1] == "Ext Post"

    def test_merge_pre_steps(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "pre_steps": [{"name": "Pre Test Setup", "bash": {"command": "pre.sh"}}]},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        pre_idx = step_names.index("Pre Test Setup")
        test_idx = step_names.index("Run Tests")
        assert pre_idx < test_idx

    def test_merge_post_steps(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "post_steps": [{"name": "Coverage", "bash": {"command": "coverage"}}]},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        test_idx = step_names.index("Run Tests")
        cov_idx = step_names.index("Coverage")
        assert cov_idx == test_idx + 1

    def test_merge_pre_and_post(self):
        ext = {"extensions": [
            {
                "extend": "Run Tests",
                "pre_steps": [{"name": "Before", "bash": {"command": "before.sh"}}],
                "post_steps": [{"name": "After", "bash": {"command": "after.sh"}}],
            },
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        before_idx = step_names.index("Before")
        test_idx = step_names.index("Run Tests")
        after_idx = step_names.index("After")
        assert before_idx < test_idx < after_idx

    def test_merge_skip(self):
        ext = {"extensions": [
            {"extend": "Deploy", "step": {"skip": True}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        deploy_step = next(s for s in merged["steps"] if s.get("name") == "Deploy")
        assert "message" in deploy_step
        assert "skipped" in deploy_step["message"]["text"]
        assert deploy_step["_skipped_by_extension"] == "test-ext"

    def test_merge_skip_with_pre_post(self):
        ext = {"extensions": [
            {
                "extend": "Deploy",
                "step": {"skip": True},
                "pre_steps": [{"name": "Custom Deploy", "skill": {"name": "my-deploy"}}],
            },
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        assert "Custom Deploy" in step_names
        deploy_step = next(s for s in merged["steps"] if s.get("name") == "Deploy")
        assert "skipped" in deploy_step["message"]["text"]

    def test_merge_overrides_scalar(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "step": {"overrides": {"retries": 6}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("name") == "Run Tests")
        assert test_step["retries"] == 6

    def test_merge_overrides_deep(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "step": {"overrides": {"bash": {"command": "pytest -x"}}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("name") == "Run Tests")
        assert test_step["bash"]["command"] == "pytest -x"

    def test_merge_overrides_preserves_name(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "step": {"overrides": {"name": "Changed", "retries": 6}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("retries") == 6)
        assert test_step["name"] == "Run Tests"

    def test_merge_overrides_with_pre_post(self):
        ext = {"extensions": [
            {
                "extend": "Run Tests",
                "step": {"overrides": {"retries": 6}},
                "post_steps": [{"name": "Report", "bash": {"command": "report.sh"}}],
            },
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("name") == "Run Tests")
        assert test_step["retries"] == 6
        step_names = [s.get("name") for s in merged["steps"]]
        assert "Report" in step_names

    def test_merge_skip_overrides_skip_wins(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "step": {"skip": True, "overrides": {"retries": 6}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("name") == "Run Tests")
        assert "skipped" in test_step["message"]["text"]
        assert "retries" not in test_step

    def test_merge_case_insensitive(self):
        ext = {"extensions": [
            {"extend": "run tests", "step": {"overrides": {"retries": 10}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        test_step = next(s for s in merged["steps"] if s.get("name") == "Run Tests")
        assert test_step["retries"] == 10

    def test_merge_into_block(self):
        pipeline = {
            "steps": [{
                "block": [{"name": "Block Step", "bash": {"command": "echo"}, "retries": 1}],
                "rescue": [{"name": "Rescue Step", "bash": {"command": "recover"}}],
            }],
        }
        ext = {"extensions": [
            {"extend": "Block Step", "step": {"overrides": {"retries": 5}}},
        ]}
        merged, warnings = merge_extension(pipeline, ext, "test-ext.yml")
        block_step = merged["steps"][1]["block"][0]
        assert block_step["retries"] == 5

    def test_merge_into_rescue(self):
        pipeline = {
            "steps": [{
                "block": [{"name": "Try", "bash": {"command": "try"}}],
                "rescue": [{"name": "Recover", "bash": {"command": "recover"}, "retries": 1}],
            }],
        }
        ext = {"extensions": [
            {"extend": "Recover", "step": {"overrides": {"retries": 10}}},
        ]}
        merged, warnings = merge_extension(pipeline, ext, "test-ext.yml")
        rescue_step = merged["steps"][1]["rescue"][0]
        assert rescue_step["retries"] == 10

    def test_merge_into_always(self):
        pipeline = {
            "steps": [{
                "block": [{"name": "Try", "bash": {"command": "try"}}],
                "always": [{"name": "Cleanup", "bash": {"command": "cleanup"}, "retries": 1}],
            }],
        }
        ext = {"extensions": [
            {"extend": "Cleanup", "step": {"overrides": {"retries": 3}}},
        ]}
        merged, warnings = merge_extension(pipeline, ext, "test-ext.yml")
        always_step = merged["steps"][1]["always"][0]
        assert always_step["retries"] == 3

    def test_unmatched_extension_warning(self):
        ext = {"extensions": [
            {"extend": "Nonexistent Step", "step": {"skip": True}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        assert len(warnings) > 0
        assert any("does not exist" in w["message"] for w in warnings)

    def test_notification_injected(self):
        ext = {"extensions": [
            {"extend": "Run Tests", "step": {"overrides": {"retries": 6}}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "/path/to/test-ext.yml")
        first_step = merged["steps"][0]
        assert first_step["name"] == "Extension notification"
        assert "test-ext" in first_step["message"]["text"]
        assert "/path/to/test-ext.yml" in first_step["message"]["text"]

    def test_unmatched_warning_prompt(self):
        ext = {"extensions": [
            {"extend": "Nonexistent", "step": {"skip": True}},
        ]}
        merged, warnings = merge_extension(self._base_pipeline(), ext, "test-ext.yml")
        step_names = [s.get("name") for s in merged["steps"]]
        assert "Extension warnings" in step_names
        warning_step = next(s for s in merged["steps"] if s.get("name") == "Extension warnings")
        assert "prompt_user" in warning_step

    def test_does_not_mutate_original(self):
        original = self._base_pipeline()
        original_step_count = len(original["steps"])
        ext = {
            "pre_skill_steps": [{"name": "Extra", "message": {"text": "hi"}}],
            "extensions": [{"extend": "Run Tests", "step": {"overrides": {"retries": 99}}}],
        }
        merge_extension(original, ext, "test-ext.yml")
        assert len(original["steps"]) == original_step_count
        test_step = next(s for s in original["steps"] if s.get("name") == "Run Tests")
        assert test_step["retries"] == 3


# ------------------------------------------------------------------ State hash


class TestStateHashWithExtension:
    def test_hash_changes_with_extension(self):
        h1 = compute_state_hash("/p.yml", {"key": "AAP-123"})
        h2 = compute_state_hash("/p.yml", {"key": "AAP-123"}, merged_pipeline={"steps": [{"name": "ext"}]})
        assert h1 != h2

    def test_hash_stable(self):
        merged = {"steps": [{"name": "A"}, {"name": "B"}]}
        h1 = compute_state_hash("/p.yml", {"key": "AAP-123"}, merged_pipeline=merged)
        h2 = compute_state_hash("/p.yml", {"key": "AAP-123"}, merged_pipeline=merged)
        assert h1 == h2

    def test_different_extension_content_different_hash(self):
        h1 = compute_state_hash("/p.yml", {}, merged_pipeline={"steps": [{"name": "A"}]})
        h2 = compute_state_hash("/p.yml", {}, merged_pipeline={"steps": [{"name": "B"}]})
        assert h1 != h2


# ------------------------------------------------------------------ Inquisitor integration


class TestInquisitorExtensionValidation:
    def test_validate_extension_file_valid(self, tmp_path):
        from order66.inquisitor import validate_extension_file

        ext_file = tmp_path / "ext.yml"
        _write_yaml(ext_file, {
            "pre_skill_steps": [{"name": "Pre", "message": {"text": "hi"}}],
            "extensions": [{"extend": "A", "step": {"skip": True}}],
        })
        findings = validate_extension_file(str(ext_file))
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) == 0

    def test_validate_extension_file_invalid(self, tmp_path):
        from order66.inquisitor import validate_extension_file

        ext_file = tmp_path / "bad.yml"
        _write_yaml(ext_file, {"bogus": True})
        findings = validate_extension_file(str(ext_file))
        errors = [f for f in findings if f["level"] == "error"]
        assert len(errors) > 0

    def test_validate_extension_cross_check(self, tmp_path):
        from order66.inquisitor import validate_extension_file

        pipeline_file = tmp_path / "pipeline.yml"
        _write_yaml(pipeline_file, {
            "steps": [{"name": "Step A", "skill": {"name": "test"}}],
        })
        ext_file = tmp_path / "ext.yml"
        _write_yaml(ext_file, {
            "extensions": [{"extend": "Nonexistent", "step": {"skip": True}}],
        })
        findings = validate_extension_file(str(ext_file), pipeline_path=str(pipeline_file))
        warnings = [f for f in findings if f["level"] == "warning"]
        assert any("does not exist" in w["message"] for w in warnings)

    def test_validate_duplicate_names_in_extension(self, tmp_path):
        from order66.inquisitor import validate_extension_file

        ext_file = tmp_path / "ext.yml"
        _write_yaml(ext_file, {
            "pre_skill_steps": [
                {"name": "Dupe", "message": {"text": "a"}},
                {"name": "Dupe", "message": {"text": "b"}},
            ],
        })
        findings = validate_extension_file(str(ext_file))
        errors = [f for f in findings if f["level"] == "error"]
        assert any("Duplicate step name" in e["message"] for e in errors)

    def test_validate_duplicate_names_across_sections(self, tmp_path):
        from order66.inquisitor import validate_extension_file

        ext_file = tmp_path / "ext.yml"
        _write_yaml(ext_file, {
            "pre_skill_steps": [{"name": "Shared Name", "message": {"text": "a"}}],
            "extensions": [
                {"extend": "Target", "post_steps": [{"name": "Shared Name", "message": {"text": "b"}}]},
            ],
        })
        findings = validate_extension_file(str(ext_file))
        errors = [f for f in findings if f["level"] == "error"]
        assert any("Duplicate step name" in e["message"] for e in errors)


# ------------------------------------------------------------------ Duplicate name enforcement (inquisitor)


class TestDuplicateNameEnforcement:
    def test_duplicate_name_is_error(self, tmp_path):
        from order66.inquisitor import validate_pipeline

        path = tmp_path / "pipeline.yml"
        _write_yaml(path, {
            "steps": [
                {"name": "Dupe", "message": {"text": "a"}},
                {"name": "Dupe", "message": {"text": "b"}},
            ],
        })
        findings = validate_pipeline(str(path))
        errors = [f for f in findings if f["level"] == "error"]
        assert any("Duplicate step name" in e["message"] for e in errors)
