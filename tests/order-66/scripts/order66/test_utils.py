"""Tests for order66.utils — hashing and canonicalization."""

from order66.utils import canonicalize_value, compute_state_hash


class TestCanonicalizeValue:
    def test_jira_key(self):
        assert canonicalize_value("AAP-12345") == "AAP-12345"

    def test_jira_url(self):
        result = canonicalize_value("https://issues.redhat.com/browse/AAP-12345")
        assert result == "AAP-12345"

    def test_anstrat_key(self):
        assert canonicalize_value("ANSTRAT-1568") == "ANSTRAT-1568"

    def test_plain_string(self):
        assert canonicalize_value("hello world") == "hello world"


class TestComputeStateHash:
    def test_deterministic(self):
        h1 = compute_state_hash("/path/to/pipeline.yml", {"jira_key": "AAP-123"})
        h2 = compute_state_hash("/path/to/pipeline.yml", {"jira_key": "AAP-123"})
        assert h1 == h2

    def test_different_vars_different_hash(self):
        h1 = compute_state_hash("/path/to/pipeline.yml", {"jira_key": "AAP-123"})
        h2 = compute_state_hash("/path/to/pipeline.yml", {"jira_key": "AAP-456"})
        assert h1 != h2

    def test_different_pipeline_different_hash(self):
        h1 = compute_state_hash("/path/a.yml", {"jira_key": "AAP-123"})
        h2 = compute_state_hash("/path/b.yml", {"jira_key": "AAP-123"})
        assert h1 != h2

    def test_var_order_independent(self):
        h1 = compute_state_hash("/p.yml", {"a": "1", "b": "2"})
        h2 = compute_state_hash("/p.yml", {"b": "2", "a": "1"})
        assert h1 == h2

    def test_empty_vars(self):
        h1 = compute_state_hash("/p.yml", {})
        h2 = compute_state_hash("/p.yml", {})
        assert h1 == h2
