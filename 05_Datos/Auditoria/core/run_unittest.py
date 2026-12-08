"""Adaptador opcional de unittest. El auditor recibe solo el resultado estructurado."""
import json
import sys
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path


class Result(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.successes = []
        self.kinds = Counter()

    def startTest(self,test):
        test_id = test.id()
        if ".EnrichmentIntegration." in test_id and any(word in test_id for word in ("manual","official")):
            kind = "documental"
        elif any(group in test_id for group in (".FixtureDatabase.",".StagingTests.",".EnrichmentIntegration.",
                                                 ".LocalIdentityPilot.",".Integration.","selective_cache_invalidation")):
            kind = "integration"
        else:
            kind = "synthetic"
        self.kinds[kind] += 1
        super().startTest(test)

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
                      "kinds": dict(result.kinds),
                      "passed_tests": result.successes,
                      "failed_tests": [test.id() for test, _ in result.errors + result.failures],
                      "skipped_tests": [test.id() for test, _ in result.skipped]}))
    sys.exit(0 if result.wasSuccessful() else 1)
