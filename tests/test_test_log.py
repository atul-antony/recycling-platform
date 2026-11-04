"""The model test log keeps a hand check across rebuilds (see build_model.write_test_log)."""
from pipeline import build_model


def test_hand_check_is_read_back(tmp_path, monkeypatch):
    log = tmp_path / "model_test_log.md"
    log.write_text(
        "| Council | Why | Year | Measure | Expected | Power BI | Pass |\n"
        "|---|---|---|---|---|---|---|\n"
        "| A | w | 2025 | Recycling rate (%) | 19.6 | 19.6 | Pass |\n"
        "| B | w | 2025 | Recycling rate (%) | 20.0 |  |  |\n"
        "\n"
        "Checked by: Raj  Date: 04-11-2026  Power BI file / commit: x\n",
        encoding="utf-8")
    monkeypatch.setattr(build_model, "TEST_LOG_FILE", log)
    entries, checked = build_model._previous_hand_check()
    assert entries == {("A", "w", "2025", "Recycling rate (%)"): ("19.6", "19.6", "Pass")}
    assert checked.startswith("Checked by: Raj")


def test_blank_template_gives_nothing(tmp_path, monkeypatch):
    log = tmp_path / "model_test_log.md"
    log.write_text(
        "| A | w | 2025 | Recycling rate (%) | 19.6 |  |  |\n"
        "Checked by: ________  Date: ________  Power BI file / commit: ________\n", encoding="utf-8")
    monkeypatch.setattr(build_model, "TEST_LOG_FILE", log)
    assert build_model._previous_hand_check() == ({}, None)
