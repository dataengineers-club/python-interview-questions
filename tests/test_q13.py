import subprocess
import sys
from pathlib import Path

from conftest import load

mod = load("chapters/05-nested-json-csv/q13_jsonl_to_csv.py")

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "q13_events.jsonl"


def run(text, tmp_path):
    """Convert JSONL text; return (report, csv file text)."""
    src = tmp_path / "in.jsonl"
    src.write_text(text, encoding="utf-8")
    out = tmp_path / "out.csv"
    report = mod.jsonl_to_csv(src, out, mod.SCHEMA)
    return report, out.read_text(encoding="utf-8")


def test_rule1_blank_lines_skipped_and_not_counted(tmp_path):
    text = (
        '{"event_id": 1, "user_id": "u1"}\n'
        "\n"
        "  \n"
        '{"event_id": 2, "user_id": "u2"}\n'
        "\t \n"
    )
    report, _ = run(text, tmp_path)
    assert report["read"] == 2
    assert report["written"] == 2
    assert report["bad"] == []


def test_rule2_csv_header_rows_and_newlines(tmp_path):
    text = (
        '{"event_id": 1, "user_id": "u1", "score": 12}\n'
        '{"event_id": "2", "user_id": "u2"}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["written"] == 2
    assert csv_text == (
        "event_id,user_id,score\n"
        "1,u1,12\n"
        "2,u2,\n"
    )


def test_rule3_int_and_str_coercion(tmp_path):
    text = (
        '{"event_id": 7, "user_id": "u7", "score": 3}\n'
        '{"event_id": " +8 ", "user_id": "u8", "score": "-2"}\n'
        '{"event_id": 9.0, "user_id": "u9"}\n'
        '{"event_id": 10, "user_id": ["u"]}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["written"] == 2
    assert csv_text.endswith("7,u7,3\n8,u8,-2\n")
    assert [row["reason"] for row in report["bad"]] == [
        "bad_type:event_id",
        "bad_type:user_id",
    ]


def test_rule4_missing_and_null(tmp_path):
    text = (
        '{"user_id": "u1", "score": 5}\n'
        '{"event_id": 2, "user_id": null, "score": null}\n'
        '{"event_id": 3, "user_id": "u3"}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert [row["reason"] for row in report["bad"]] == [
        "missing:event_id",
        "missing:user_id",
    ]
    assert report["written"] == 1
    assert "3,u3,\n" in csv_text


def test_rule5_first_failure_in_schema_order(tmp_path):
    text = (
        "not json\n"
        "[1, 2]\n"
        '{"user_id": 5, "score": "x"}\n'
        '{"event_id": true, "user_id": 42}\n'
    )
    report, _ = run(text, tmp_path)
    assert [row["reason"] for row in report["bad"]] == [
        "invalid_json",
        "not_object",
        "missing:event_id",
        "bad_type:event_id",
    ]


def test_rule6_unknown_fields_dropped_counted_sorted(tmp_path):
    text = (
        '{"event_id": 1, "user_id": "u1", "z": 1}\n'
        '{"event_id": 2, "user_id": "u2", "a": 1, "z": 2}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["unknown_fields"] == {"a": 1, "z": 2}
    assert list(report["unknown_fields"]) == ["a", "z"]
    assert csv_text == (
        "event_id,user_id,score\n"
        "1,u1,\n"
        "2,u2,\n"
    )


def test_rule7_sample_report_reconciles(tmp_path):
    out = tmp_path / "out.csv"
    report = mod.jsonl_to_csv(SAMPLE, out, mod.SCHEMA)
    assert report == {
        "read": 9,
        "written": 3,
        "bad": [
            {"line": 4, "reason": "bad_type:user_id"},
            {"line": 6, "reason": "missing:user_id"},
            {"line": 7, "reason": "invalid_json"},
            {"line": 8, "reason": "not_object"},
            {"line": 9, "reason": "bad_type:event_id"},
            {"line": 10, "reason": "bad_type:score"},
        ],
        "unknown_fields": {"debug": 1, "source": 2},
    }
    assert report["read"] == (
        report["written"] + len(report["bad"])
    )
    assert out.read_text(encoding="utf-8") == (
        "event_id,user_id,score\n"
        "1,u1,12\n"
        "2,u2,\n"
        "4,u4,7\n"
    )


def test_edge_bool_in_an_int_field_is_rejected(tmp_path):
    text = (
        '{"event_id": true, "user_id": "u1"}\n'
        '{"event_id": 2, "user_id": "u2", "score": false}\n'
    )
    report, _ = run(text, tmp_path)
    assert report["written"] == 0
    assert [row["reason"] for row in report["bad"]] == [
        "bad_type:event_id",
        "bad_type:score",
    ]


def test_edge_float_in_an_int_field_is_rejected(tmp_path):
    text = (
        '{"event_id": 1.5, "user_id": "u1"}\n'
        '{"event_id": 2, "user_id": "u2", "score": 3.0}\n'
    )
    report, _ = run(text, tmp_path)
    assert report["written"] == 0
    assert [row["reason"] for row in report["bad"]] == [
        "bad_type:event_id",
        "bad_type:score",
    ]


def test_edge_optional_null_is_an_empty_cell(tmp_path):
    text = '{"event_id": 1, "user_id": "u1", "score": null}\n'
    report, csv_text = run(text, tmp_path)
    assert report["bad"] == []
    assert report["written"] == 1
    assert csv_text == "event_id,user_id,score\n1,u1,\n"


def test_edge_comma_and_quote_in_a_string_cell(tmp_path):
    text = '{"event_id": 1, "user_id": "a,b\\"c", "score": 2}\n'
    report, csv_text = run(text, tmp_path)
    assert report["written"] == 1
    assert csv_text.endswith('"a,b""c",2\n')


def test_edge_unknown_fields_on_a_bad_record_count(tmp_path):
    text = (
        '{"event_id": "x", "user_id": "u1", "trace": 1}\n'
        '{"event_id": 2, "user_id": "u2", "trace": 2}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["unknown_fields"] == {"trace": 2}
    assert "trace" not in csv_text
    assert report["written"] == 1


def test_g16_nonstandard_constants_are_invalid_json(tmp_path):
    text = (
        '{"event_id": 1, "user_id": "u1", "extra": NaN}\n'
        '{"event_id": 2, "user_id": "u2", "x": -Infinity}\n'
        '{"event_id": 3, "user_id": "u3"}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert [row["reason"] for row in report["bad"]] == [
        "invalid_json",
        "invalid_json",
    ]
    assert csv_text == "event_id,user_id,score\n3,u3,\n"


def test_g25_stated_leniency_int_cast_takes_underscores(tmp_path):
    report, csv_text = run(
        '{"event_id": "1_000", "user_id": "u1"}\n', tmp_path
    )
    assert report["bad"] == []
    assert csv_text.endswith("1000,u1,\n")


def test_g62_huge_integer_is_reported_not_fatal(tmp_path):
    text = (
        '{"event_id": ' + "1" * 5000 + ', "user_id": "u1"}\n'
        '{"event_id": 2, "user_id": "u2"}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["bad"] == [{"line": 1, "reason": "invalid_json"}]
    assert report["written"] == 1
    assert csv_text.endswith("2,u2,\n")


def test_g63_lone_surrogate_is_bad_type_not_fatal(tmp_path):
    text = (
        '{"event_id": 1, "user_id": "\\ud800"}\n'
        '{"event_id": 2, "user_id": "u2"}\n'
    )
    report, csv_text = run(text, tmp_path)
    assert report["bad"] == [
        {"line": 1, "reason": "bad_type:user_id"}
    ]
    assert csv_text == "event_id,user_id,score\n2,u2,\n"


def test_demo_stdout_matches_expected_file():
    script = (
        ROOT
        / "chapters/05-nested-json-csv"
        / "q13_jsonl_to_csv.py"
    )
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        check=True,
    )
    expected = ROOT / "tests" / "expected" / "q13.txt"
    assert done.stdout == expected.read_bytes()
