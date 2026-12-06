import os
import unittest
from unittest import mock

import load_integration


class IntegrationSettingsTest(unittest.TestCase):
    def test_lit_l_environnement(self):
        env = {"INTEGRATION_USER": "u", "INTEGRATION_PASSWORD": "p", "ORACLE_DSN": "h:1/s"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(
                load_integration.integration_settings(), {"user": "u", "password": "p", "dsn": "h:1/s"}
            )

    def test_variable_manquante(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                load_integration.integration_settings()


if __name__ == "__main__":
    unittest.main()
