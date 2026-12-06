from agrodron.service import priority_for

def test_critical_always_critical():
    assert priority_for("critical", 0.2) == "critical"

def test_high_confidence():
    assert priority_for("high", 0.9) == "high"

def test_medium():
    assert priority_for("medium", 0.5) == "medium"

def test_low():
    assert priority_for("low", 0.3) == "low"
