import unittest

from prechecks import validate_input


def make_curriculum(*course_ids):
    return {
        "nhom_hoc_phan": [
            {
                "danh_sach_hoc_phan": [
                    {
                        "ma_hoc_phan": course_id,
                        "ten_hoc_phan": f"Môn {course_id}",
                        "so_tin_chi": 3,
                    }
                    for course_id in course_ids
                ]
            }
        ]
    }


def edge(source, target):
    return {"source": source, "target": target}


class TestPrechecks(unittest.TestCase):
    def test_valid_shared_prerequisite(self):

        result = validate_input(
            make_curriculum("A", "B", "C"),
            [edge("A", "B"), edge("A", "C")],
        )
        self.assertTrue(result["valid"])
        self.assertIsNone(result["cycle"])

    def test_unknown_source(self):
        result = validate_input(
            make_curriculum("A"),
            [edge("UNKNOWN", "A")],
        )
        self.assertFalse(result["valid"])
        errors = result["errors"]
        self.assertIn("UNKNOWN", " ".join(errors))

    def test_target_outside_curriculum_is_ignored(self):
        result = validate_input(
            make_curriculum("A"),
            [edge("A", "UNKNOWN")],
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["errors"], [])

    def test_missing_field(self):
        result = validate_input(
            make_curriculum("A"),
            [{"source": "A"}],
        )
        self.assertFalse(result["valid"])

    def test_wrong_field_type(self):
        result = validate_input(
            make_curriculum("A"),
            [{"source": ["A"], "target": "A"}],
        )
        self.assertFalse(result["valid"])

    def test_self_dependency(self):
        result = validate_input(
            make_curriculum("A"),
            [edge("A", "A")],
        )
        self.assertFalse(result["valid"])
        self.assertEqual(result["cycle"], ["A", "A"])

    def test_two_course_cycle(self):
        result = validate_input(
            make_curriculum("A", "B"),
            [edge("A", "B"), edge("B", "A")],
        )
        self.assertFalse(result["valid"])
        self.assertEqual(result["cycle"], ["A", "B", "A"])

    def test_cycle_in_disconnected_component(self):

        result = validate_input(
            make_curriculum("A", "B", "C", "D", "E"),
            [
                edge("A", "B"),
                edge("C", "D"),
                edge("D", "E"),
                edge("E", "C"),
            ],
        )
        self.assertFalse(result["valid"])
        self.assertEqual(result["cycle"], ["C", "D", "E", "C"])

    def test_duplicate_edge_is_warning(self):
        result = validate_input(
            make_curriculum("A", "B"),
            [edge("A", "B"), edge("A", "B")],
        )
        self.assertTrue(result["valid"])
        warnings = result["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertEqual(result["dependency_count"], 1)

    def test_same_course_in_multiple_groups(self):
        curriculum = make_curriculum("A")
        curriculum["nhom_hoc_phan"].append(
            make_curriculum("A")["nhom_hoc_phan"][0]
        )
        result = validate_input(curriculum, [])
        self.assertTrue(result["valid"])
        self.assertEqual(result["course_count"], 1)

    def test_conflicting_course_information(self):
        curriculum = make_curriculum("A")
        other_group = make_curriculum("A")["nhom_hoc_phan"][0]
        other_group["danh_sach_hoc_phan"][0]["so_tin_chi"] = 4
        curriculum["nhom_hoc_phan"].append(other_group)

        result = validate_input(curriculum, [])
        self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main()