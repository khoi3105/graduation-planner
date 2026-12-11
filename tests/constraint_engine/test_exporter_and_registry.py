import json

from constraints_engine.exporter import (
    export_schedule_to_json,
    schedule_to_dict,
    schedule_to_json_str,
)
from constraints_engine.solver import DiagnosticReport, RelaxationStep, RootCauseType
from constraints_engine.wrapper import ConstraintRegistry
from curriculum.schema import ScheduledCourse, SolverOutput, TermSchedule


def sample_output():
    return SolverOutput(
        status="OPTIMAL",
        schedule=[
            TermSchedule(
                term=1,
                total_credits=3,
                courses=[
                    ScheduledCourse(
                        course_id="A0000001",
                        name="Foundations",
                        credits=3,
                        group_id="G_BB",
                    )
                ],
            )
        ],
    )


def test_schedule_export_preserves_term_and_course_details():
    output = sample_output()

    exported = schedule_to_dict(output, include_status=True)
    assert isinstance(exported, dict)

    assert exported["status"] == "OPTIMAL"
    assert exported["so_hoc_ky"] == 1
    assert exported["tong_tin_chi"] == 3
    assert exported["lo_trinh_theo_hoc_ky"][0]["danh_sach_mon"] == [
        {
            "ma_mon": "A0000001",
            "ten_mon": "Foundations",
            "tin_chi": 3,
            "nhom": "G_BB",
        }
    ]


def test_schedule_export_supports_list_and_empty_output():
    output = sample_output()
    empty = SolverOutput(status="INFEASIBLE", schedule=[])
    exported_list = schedule_to_dict(output, as_list=True)

    assert isinstance(exported_list, list)
    assert exported_list[0]["hoc_ky"] == 1
    assert schedule_to_dict(empty) == {
        "so_hoc_ky": 0,
        "tong_tin_chi": 0,
        "lo_trinh_theo_hoc_ky": [],
    }
    assert schedule_to_dict(empty, as_list=True) == []


def test_schedule_json_and_file_export_are_utf8_json(tmp_path):
    output = sample_output()
    json_text = schedule_to_json_str(output, include_status=True)
    target = tmp_path / "schedule.json"
    exported_path = export_schedule_to_json(output, target, include_status=True)

    assert json.loads(json_text)["status"] == "OPTIMAL"
    assert json.loads(target.read_text(encoding="utf-8"))["tong_tin_chi"] == 3
    assert exported_path == str(target.resolve())


def test_constraint_registry_assigns_bits_and_supports_lookup():
    registry = ConstraintRegistry()

    def first_rule(*_args):
        return None

    def second_rule(*_args):
        return None

    registry.append(first_rule).append(second_rule, name="SECOND", bit=8)
    first = registry.get_rule_by_name("first_rule")
    second = registry.get_rule_by_bit(8)

    assert len(registry) == 2
    assert registry.total_mask() == 9
    assert first is not None
    assert second is not None
    assert first.bit == 1
    assert second.name == "SECOND"
    assert [rule.name for rule in registry] == ["first_rule", "SECOND"]


def test_diagnostic_report_text_contains_findings_and_relaxation_history():
    report = DiagnosticReport(
        is_infeasible=True,
        root_cause_type=RootCauseType.CAPACITY_OVERFLOW,
        root_cause_title="Capacity overflow",
        explanation="The available capacity is insufficient.",
        culprits=["G_BB needs 8 credits"],
        actionable_recommendations=["Increase the credit cap."],
        relaxation_history=[
            RelaxationStep(
                level=0,
                rule_name="Increase cap",
                description="Raise max credits",
                status="FEASIBLE",
                is_feasible=True,
            )
        ],
    )

    text = report.to_text_report()

    assert "Capacity overflow" in text
    assert "G_BB needs 8 credits" in text
    assert "Increase the credit cap." in text
    assert "Increase cap" in text
