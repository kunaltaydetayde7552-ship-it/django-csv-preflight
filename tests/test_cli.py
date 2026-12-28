import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib import metadata
from unittest.mock import patch

from csvpreflight.cli import main
from csvpreflight.core import Issue


class VersionTests(unittest.TestCase):
    def assert_version(self, expected):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            main(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertEqual(output.getvalue(), expected + "\n")

    def test_installed_version(self):
        with patch.object(metadata, "version", return_value="1.2.3") as version:
            self.assert_version("1.2.3")
            version.assert_called_once_with("django-csv-preflight")

    def test_uninstalled_version(self):
        with patch.object(metadata, "version", side_effect=metadata.PackageNotFoundError):
            self.assert_version("unknown")


class OutputTests(unittest.TestCase):
    def run_main(self, *arguments, issues=()):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch("csvpreflight.cli.check", return_value=list(issues)), redirect_stdout(stdout), redirect_stderr(stderr):
            result = main(["students.csv", *arguments])
        return result, stdout.getvalue(), stderr.getvalue()

    def test_text_output_is_unchanged(self):
        result, stdout, stderr = self.run_main(
            issues=[Issue(3, "Required value is blank: name", "required_blank", "name")]
        )
        self.assertEqual(result, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Line 3: Required value is blank: name\n")

    def test_json_valid_output(self):
        result, stdout, stderr = self.run_main("--format", "json")
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(stdout), {"valid": True, "issues": []})
        self.assertEqual(stderr, "")

    def test_json_invalid_output_contains_issue_fields(self):
        result, stdout, stderr = self.run_main(
            "--format", "json",
            issues=[Issue(3, "Required value is blank: name", "required_blank", "name")]
        )
        self.assertEqual(result, 1)
        self.assertEqual(json.loads(stdout), {
            "valid": False,
            "issues": [{
                "line": 3,
                "code": "required_blank",
                "column": "name",
                "message": "Required value is blank: name",
            }],
        })
        self.assertEqual(stderr, "")

    def test_json_read_error_keeps_empty_stdout_and_exit_two(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch("csvpreflight.cli.check", side_effect=OSError("not found")), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            result = main(["students.csv", "--format", "json"])
        self.assertEqual(result, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertTrue(stderr.getvalue().startswith("Could not read CSV: "))
