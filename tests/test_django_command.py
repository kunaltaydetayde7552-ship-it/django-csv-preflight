import io
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path


@unittest.skipUnless(find_spec("django"), "Django is not installed")
class DjangoCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import django
        from django.conf import settings

        settings.configure(INSTALLED_APPS=["csvpreflight"])
        django.setup()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "students.csv"
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()

    def run_command(self, **options):
        from django.core.management import call_command

        call_command("csv_preflight", str(self.path),
                     stdout=self.stdout, stderr=self.stderr, **options)

    def run_failing_command(self, **options):
        from django.core.management import CommandError

        with self.assertRaises(CommandError) as caught:
            self.run_command(**options)
        self.assertEqual(self.stdout.getvalue(), "")
        return caught.exception

    def test_valid_file(self):
        self.path.write_text("id,name\n1,Ali\n", encoding="utf-8")
        self.run_command(required=["name"], unique=["id"])
        self.assertEqual(self.stdout.getvalue(), "CSV passed.\n")
        self.assertEqual(self.stderr.getvalue(), "")

    def test_two_issues(self):
        self.path.write_text("id,name\n1,Ali\n1,\n", encoding="utf-8")
        error = self.run_failing_command(required=["name"], unique=["id"])
        self.assertEqual(str(error), "2 issue(s) found.")
        self.assertEqual(error.returncode, 1)
        self.assertEqual(len(self.stderr.getvalue().splitlines()), 2)

    def test_missing_file(self):
        error = self.run_failing_command()
        self.assertIn("Could not read CSV", str(error))
        self.assertEqual(error.returncode, 2)

    def test_json_with_unique_together_and_pattern(self):
        from django.core.management import CommandError

        self.path.write_text("id,day\nS01,Mon\nS02,Tue\nS02,Tue\n", encoding="utf-8")
        with self.assertRaises(CommandError) as caught:
            self.run_command(format="json", unique_together=[["id", "day"]], pattern=[["day", "Mon"]])
        self.assertEqual(caught.exception.returncode, 1)
        self.assertEqual(self.stderr.getvalue(), "")
        self.assertEqual(json.loads(self.stdout.getvalue()), {
            "valid": False,
            "issues": [
                {"line": 3, "code": "pattern_mismatch", "column": "day",
                 "message": "Value does not match the pattern: day"},
                {"line": 4, "code": "duplicate_combination", "column": None,
                 "message": "Duplicate values in id, day (first seen on line 3)"},
                {"line": 4, "code": "pattern_mismatch", "column": "day",
                 "message": "Value does not match the pattern: day"},
            ],
        })
