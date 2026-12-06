import unittest

from ingest import quality


def results(**anomalies):
    """Tous les contrôles conformes, sauf ceux passés en argument."""
    return {**{c.name: 0 for c in quality.CHECKS}, **anomalies}


class EvaluateTest(unittest.TestCase):
    def test_all_checks_ok(self):
        self.assertEqual(quality.evaluate(results()), results())

    def test_blocking_failures_are_all_reported(self):
        with self.assertLogs("ingest.quality", "ERROR"), self.assertRaises(quality.QualityError) as ctx:
            quality.evaluate(results(fraicheur=1, mart_incoherent=2))
        self.assertIn("fraicheur", str(ctx.exception))
        self.assertIn("mart_incoherent", str(ctx.exception))

    def test_warning_does_not_fail(self):
        with self.assertLogs("ingest.quality", "WARNING") as logs:
            quality.evaluate(results(jours_incomplets=3))
        self.assertIn("ALERTE", logs.output[0])


class ChecksTest(unittest.TestCase):
    def test_names_are_unique_and_schemas_known(self):
        names = [c.name for c in quality.CHECKS]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(c.schema in quality.SETTINGS for c in quality.CHECKS))

    def test_checks_are_read_only(self):
        for check in quality.CHECKS:
            self.assertTrue(check.sql.strip().startswith("SELECT"), check.name)


if __name__ == "__main__":
    unittest.main()
