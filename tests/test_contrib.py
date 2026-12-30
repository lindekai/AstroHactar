from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_collect_logs_script_has_only_placeholders():
    text = (ROOT / "contrib" / "windows" / "collect-logs.cmd").read_text(encoding="utf-8")
    assert "robocopy" in text and "/XO" in text
    assert "%LOCALAPPDATA%\\NINA\\Logs" in text and "PHD2_GuideLog_*.txt" in text
    assert "DebugLog" not in text.replace("PHD2_DebugLog files are not copied", "")
    assert "C:\\Users\\" not in text


def test_docs_link_each_other():
    en = (ROOT / "docs" / "collect-logs.md").read_text(encoding="utf-8")
    de = (ROOT / "docs" / "collect-logs.de.md").read_text(encoding="utf-8")
    assert "collect-logs.de.md" in en and "collect-logs.md" in de
    assert "External Script" in en and "External Script" in de
    assert "Task Scheduler" in en and "Aufgabenplanung" in de
