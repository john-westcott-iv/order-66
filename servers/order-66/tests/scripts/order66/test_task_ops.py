"""Tests for task operations system in PipelineEngine."""

from conftest import execute_past_setup
from order66.engine import PipelineEngine


class TestTaskOps:
    def test_setup_emitted_on_first_call(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        output = engine.execute()
        assert output["type"] == "setup"
        assert len(output["task_ops"]) == 2
        assert output["task_ops"][0] == {"op": "create", "subject": "s1"}
        assert output["task_ops"][1] == {"op": "create", "subject": "s2"}

    def test_setup_skips_goto_steps(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "Target", "skill": {"name": "t"}, "register": "r"},
                {"name": "Check", "when": "{{ r.value < 3 }}", "goto": "Target"},
                {"name": "After", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        output = engine.execute()
        subjects = [op["subject"] for op in output["task_ops"]]
        assert "Check" not in subjects
        assert "Target" in subjects
        assert "After" in subjects

    def test_task_ids_stored_from_result(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [{"name": "s1", "skill": {"name": "t"}}],
        })
        engine = PipelineEngine(path)
        engine.execute()
        engine.execute({"status": "success", "task_ids": {"s1": "42"}})
        state = engine._load_state()
        assert state.task_ids == {"s1": "42"}
        assert state.needs_task_setup is False

    def test_first_instruction_has_in_progress_op(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        engine.execute()
        output = engine.execute({"status": "success", "task_ids": {"s1": "1", "s2": "2"}})
        assert output["type"] == "instruction"
        in_progress = [op for op in output.get("task_ops", []) if op.get("status") == "in_progress"]
        assert len(in_progress) == 1
        assert in_progress[0]["taskId"] == "1"

    def test_completed_step_drops_task_id(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "skill": {"name": "t2"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {}})
        completed = [op for op in output.get("task_ops", []) if op.get("status") == "completed"]
        assert any(op["taskId"] == "1" for op in completed)
        state = engine._load_state()
        assert "s1" not in state.task_ids

    def test_internal_step_emits_complete_op(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "bash": {"command": "echo '{\"ok\": true}'"}, "register": "r"},
                {"name": "s2", "skill": {"name": "t"}},
            ],
        })
        engine = PipelineEngine(path)
        engine.execute()
        output = engine.execute({"status": "success", "task_ids": {"s1": "1", "s2": "2"}})
        completed = [op for op in output.get("task_ops", []) if op.get("status") == "completed"]
        assert any(op["taskId"] == "1" for op in completed)
        in_progress = [op for op in output.get("task_ops", []) if op.get("status") == "in_progress"]
        assert any(op["taskId"] == "2" for op in in_progress)

    def test_skip_emits_complete_op(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}, "when": "{{ false }}"},
                {"name": "s2", "skill": {"name": "t2"}},
            ],
        })
        engine = PipelineEngine(path)
        engine.execute()
        output = engine.execute({"status": "success", "task_ids": {"s1": "1", "s2": "2"}})
        completed = [op for op in output.get("task_ops", []) if op.get("status") == "completed"]
        assert any(op["taskId"] == "1" for op in completed)

    def test_goto_emits_create(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "Target", "skill": {"name": "counter"}, "register": "r"},
                {"name": "Check", "when": "{{ r.value < 3 }}", "goto": "Target"},
                {"name": "After", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"status": "success", "result": {"value": 1}})
        creates = [op for op in output.get("task_ops", []) if op["op"] == "create"]
        assert any(op["subject"] == "Target" for op in creates)

    def test_resume_emits_setup(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "skill": {"name": "t2"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        output = engine.execute({"decision": "resume"})
        assert output["type"] == "setup"

    def test_progress_indicator_format(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "skill": {"name": "t2"}},
                {"name": "s3", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        engine.execute()
        output = engine.execute({"status": "success", "task_ids": {"s1": "1", "s2": "2", "s3": "3"}})
        in_progress = [op for op in output.get("task_ops", []) if op.get("status") == "in_progress"]
        assert len(in_progress) == 1
        assert "[1/3]" in in_progress[0]["activeForm"]

    def test_resume_creates_tasks_for_remaining_steps(self, pipeline_factory, state_dir):
        path = pipeline_factory({
            "vars": {}, "steps": [
                {"name": "s1", "skill": {"name": "t"}},
                {"name": "s2", "skill": {"name": "t2"}},
                {"name": "s3", "message": {"text": "done"}},
            ],
        })
        engine = PipelineEngine(path)
        execute_past_setup(engine)
        engine.execute({"status": "success", "result": {}})
        resume_setup = engine.execute({"decision": "resume"})
        assert resume_setup["type"] == "setup"
        subjects = [op["subject"] for op in resume_setup["task_ops"]]
        assert "s1" not in subjects
        assert "s2" in subjects
        assert "s3" in subjects
