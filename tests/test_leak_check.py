import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import leak_check


def test_built_in_rules_hit_real_values_and_pass_placeholders():
    real_path = "/".join(["", "Users", "someone", "repo"])
    real_mail = "@".join(["someone", "company.de"])
    lines = [("a", real_path), ("b", real_mail), ("c", "/Users/me/work"),
             ("d", "git@github.com:o/r.git")]
    found = leak_check.scan(lines, leak_check.BUILT_IN)
    assert found == ["a: home folder path", "b: email address"]


def test_private_words_are_reported_without_the_word(monkeypatch):
    monkeypatch.setenv("PWC_LEAK_WORDS", "# comment\nsecretclient\n")
    found = leak_check.scan([("f:1", "For SecretClient.")],
                            leak_check.private_rules())
    assert found == ["f:1: private word 2"]
