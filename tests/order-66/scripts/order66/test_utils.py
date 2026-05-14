"""Tests for order66.utils — chain code canonicalization and constants."""

from order66.utils import canonicalize_chain_code


class TestChainCode:
    def test_jira_key(self):
        assert canonicalize_chain_code("AAP-12345") == "AAP-12345"

    def test_jira_url(self):
        result = canonicalize_chain_code("https://issues.redhat.com/browse/AAP-12345")
        assert result == "AAP-12345"

    def test_anstrat_key(self):
        assert canonicalize_chain_code("ANSTRAT-1568") == "ANSTRAT-1568"

    def test_lowercase(self):
        assert canonicalize_chain_code("aap-999") == "AAP-999"

    def test_arbitrary_string(self):
        result = canonicalize_chain_code("my custom id!")
        assert "!" not in result
