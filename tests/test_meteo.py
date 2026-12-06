import copy
import os
import unittest
from unittest import mock

from ingest import meteo as m

ECHANTILLON = {
    "latitude": 48.85,
    "longitude": 2.35,
    "generationtime_ms": 0.0778,
    "current": {"time": "2026-12-06T22:00", "temperature_2m": 2.2, "wind_speed_10m": 7.9},
}


class ComputeHashTest(unittest.TestCase):
    def test_ignore_les_champs_volatils(self):
        autre = copy.deepcopy(ECHANTILLON)
        autre["generationtime_ms"] = 0.0543
        self.assertEqual(m.compute_hash(ECHANTILLON), m.compute_hash(autre))

    def test_change_si_une_mesure_change(self):
        autre = copy.deepcopy(ECHANTILLON)
        autre["current"]["temperature_2m"] = 3.0
        self.assertNotEqual(m.compute_hash(ECHANTILLON), m.compute_hash(autre))

    def test_independant_de_l_ordre_des_cles(self):
        inverse = dict(reversed(list(ECHANTILLON.items())))
        self.assertEqual(m.compute_hash(ECHANTILLON), m.compute_hash(inverse))

    def test_format_sha256(self):
        empreinte = m.compute_hash(ECHANTILLON)
        self.assertEqual(len(empreinte), 64)
        int(empreinte, 16)  # lève une erreur si ce n'est pas de l'hexadécimal


class DbSettingsTest(unittest.TestCase):
    def test_variable_manquante(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                m.db_settings()

    def test_dsn_par_defaut(self):
        env = {"ORACLE_USER": "u", "ORACLE_PASSWORD": "p"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(m.db_settings()["dsn"], "localhost:1521/FREEPDB1")


if __name__ == "__main__":
    unittest.main()
