import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import mongomock
from flask import Flask
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin/backend"))
from app.routes.health_routes import register_health_routes


class PortalCount(unittest.TestCase):
    def test_usage(self):
        db = mongomock.MongoClient().test
        db.users.insert_many([{"role": "user", "email": "private"},
                              {"role": "user", "blocked": True},
                              {"role": "admin"}, {"role": "hr"},
                              {"role": "technical_admin"}])
        app = Flask(__name__)
        app.register_blueprint(register_health_routes(SimpleNamespace(db=db), "/api/v1"))
        client = app.test_client()
        path = "/api/v1/portal/usage"
        with patch.dict(os.environ, QTIME_USAGE_TOKEN="a"*32):
            self.assertEqual(client.get(path).status_code, 403)
            response = client.get(path, headers={"X-QTime-Token": "a"*32})
            self.assertEqual(response.get_json(), {"employees": 1})
