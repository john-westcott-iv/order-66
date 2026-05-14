"""Tests for order66.resolver — Jinja2 template resolution."""

from order66.resolver import JinjaResolver


class TestJinjaResolver:
    def test_simple_variable(self):
        resolver = JinjaResolver({"name": "world"})
        assert resolver.resolve("{{ name }}") == "world"

    def test_no_template(self):
        resolver = JinjaResolver({})
        assert resolver.resolve("plain string") == "plain string"

    def test_nested_dict(self):
        resolver = JinjaResolver({"x": "1"})
        result = resolver.resolve({"key": "{{ x }}", "static": "ok"})
        assert result == {"key": 1, "static": "ok"}

    def test_list_resolution(self):
        resolver = JinjaResolver({"x": "a"})
        result = resolver.resolve(["{{ x }}", "b"])
        assert result == ["a", "b"]

    def test_json_parse(self):
        resolver = JinjaResolver({"x": "true"})
        result = resolver.resolve("{{ x }}")
        assert result is True

    def test_condition_true(self):
        resolver = JinjaResolver({"x": True})
        assert resolver.evaluate_condition("{{ x }}") is True

    def test_condition_false(self):
        resolver = JinjaResolver({"x": False})
        assert resolver.evaluate_condition("{{ x }}") is False

    def test_condition_expression(self):
        resolver = JinjaResolver({"x": 5})
        assert resolver.evaluate_condition("{{ x > 3 }}") is True
        assert resolver.evaluate_condition("{{ x > 10 }}") is False

    def test_undefined_returns_false(self):
        resolver = JinjaResolver({})
        assert resolver.evaluate_condition("{{ undefined_var }}") is False

    def test_filter_default(self):
        resolver = JinjaResolver({})
        result = resolver.resolve("{{ missing | default('fallback') }}")
        assert result == "fallback"
