"""Adaptador opcional de unittest. El auditor recibe solo el resultado estructurado."""
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path


class Result(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.successes = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.successes.append(test.id())


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    with redirect_stdout(sys.stderr):
        tests = unittest.defaultTestLoader.discover(str(root / "07_Pruebas"))
        result = unittest.TextTestRunner(verbosity=1, resultclass=Result).run(tests)
    failed = len(result.errors) + len(result.failures) + len(result.unexpectedSuccesses)
    skipped = len(result.skipped) + len(result.expectedFailures)
    print(json.dumps({"total": result.testsRun, "passed": result.testsRun - failed - skipped,
                      "failed": failed, "skipped": skipped,
                      "passed_tests": result.successes,
                      "failed_tests": [test.id() for test, _ in result.errors + result.failures],
                      "skipped_tests": [test.id() for test, _ in result.skipped]}))
    sys.exit(0 if result.wasSuccessful() else 1)
