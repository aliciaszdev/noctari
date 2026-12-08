import unittest
from pathlib import Path

from test_compendium import ROOT
from common import REPORTS, write_json


if __name__=="__main__":
    suite = unittest.defaultTestLoader.discover(str(ROOT / "07_Pruebas"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failures = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    write_json(REPORTS / "test_report.json", {
        "total": result.testsRun,
        "passed": result.testsRun - failures - skipped,
        "failed": failures,
        "skipped": skipped,
        "runner": Path(__file__).name
    })
    raise SystemExit(0 if result.wasSuccessful() else 1)
