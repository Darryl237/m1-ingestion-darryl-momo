import os
import unittest
from unittest import mock

import purge_staging


class RetentionDaysTest(unittest.TestCase):
    def test_defaut_30_jours(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(purge_staging.retention_days(), 30)

    def test_lit_la_variable_d_environnement(self):
        with mock.patch.dict(os.environ, {"RETENTION_DAYS": "7"}, clear=True):
            self.assertEqual(purge_staging.retention_days(), 7)

    def test_l_argument_prime_sur_l_environnement(self):
        with mock.patch.dict(os.environ, {"RETENTION_DAYS": "7"}, clear=True):
            self.assertEqual(purge_staging.retention_days("14"), 14)

    def test_refuse_zero_negatif_et_texte(self):
        for bad in ("0", "-3", "abc"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                purge_staging.retention_days(bad)


if __name__ == "__main__":
    unittest.main()
