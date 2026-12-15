"""Faux objets pour tester les connecteurs sans base : un curseur et une connexion en mémoire."""
from types import SimpleNamespace

import oracledb


def oracle_error(code):
    """Une erreur Oracle factice avec le code voulu (1 = ORA-00001, violation d'unicité)."""
    return oracledb.IntegrityError(SimpleNamespace(code=code, message=f"ORA-{code:05d}"))


class FakeCursor:
    """Imite le curseur : refuse (ORA-00001) une ligne dont (source, external_id, hash) existe."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.requetes.append(sql)
        source, _endpoint, external_id, _run_id, _payload, payload_hash = params
        cle = (source, external_id, payload_hash)
        if self.conn.fail_with is not None:
            raise oracle_error(self.conn.fail_with)
        if cle in self.conn.lignes:
            raise oracle_error(1)
        self.conn.lignes.add(cle)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConn:
    """Imite la connexion. `evenements` garde l'ordre des commits et des checkpoints."""

    def __init__(self, fail_with=None):
        self.lignes = set()
        self.requetes = []
        self.evenements = []
        self.fail_with = fail_with

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.evenements.append("commit")
