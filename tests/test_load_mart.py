import os
import unittest
from unittest import mock

import load_mart


class MartSettingsTest(unittest.TestCase):
    def test_lit_l_environnement(self):
        env = {"MART_USER": "u", "MART_PASSWORD": "p", "ORACLE_DSN": "h:1/s"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(load_mart.mart_settings(), {"user": "u", "password": "p", "dsn": "h:1/s"})

    def test_variable_manquante(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_mart.mart_settings()


if __name__ == "__main__":
    unittest.main()
