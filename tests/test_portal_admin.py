import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import mongomock
from flask import Flask
from flask_jwt_extended import JWTManager, jwt_required

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin/backend"))
from app.routes.auth_routes import register_auth_routes
from app.hr.routes import principal, register_hr_routes, register_hr_errors
from app.portal_admin import valid_portal_claims
from app.repositories.user_repository import UserRepository


class PortalAdminTest(unittest.TestCase):
    def test_dashboard_source_reads_badges_only_once(self):
        from app.hr.service import HRService
        db = mongomock.MongoClient().test
        db.users.insert_many([dict(username=f"test{i}",role="user") for i in range(12)])
        args = {"start":"2026-01-05","end":"2026-01-06"}
        with patch.object(db.badge_logs, "find", wraps=db.badge_logs.find) as reads:
            rows = list(HRService(db).detailed_rows(args))
            self.assertEqual(len(rows), 12)
            self.assertEqual(reads.call_count, 1)
            for row, detail in rows:
                self.assertEqual(row["employee"], detail["employee"])

    def test_admin_exchange_and_revocation(self):
        mongo = Mock()
        mongo.db = mongomock.MongoClient().test
        uid = mongo.db.users.insert_one(dict(username="pilot", role="admin")).inserted_id
        auth = Mock()
        auth.user_repository = UserRepository(mongo)
        app = Flask(__name__)
        app.config["JWT_SECRET_KEY"] = "test" * 12
        jwt = JWTManager(app)
        jwt.token_verification_loader(lambda _, claims: valid_portal_claims(auth.user_repository, claims))
        app.register_blueprint(register_auth_routes(auth, "/api/v1"))

        service = Mock()
        service.db = mongo.db
        app.extensions["hr_service"] = service
        app.register_blueprint(register_hr_routes(service, "/api/v1"))
        register_hr_errors(app)

        @app.get("/check")
        @jwt_required()
        def check():
            return principal()["role"]

        client = app.test_client()
        path = "/api/v1/portal/admin"
        headers = {"X-QTime-SSO": "s"*40}
        with patch.dict(os.environ, QTIME_SSO_TOKEN="s"*40, QTIME_USAGE_TOKEN="r"*40,
                        QTIME_ADMIN_MAP='{"42":"%s"}' % uid):
            def login(subject="42", key=headers):
                return client.post(path, headers=key, json={"subject": subject, "role": "admin"})
            self.assertEqual(login(key={}).status_code, 403)
            self.assertEqual(login(key={"X-QTime-SSO": "r"*40}).status_code, 403)
            self.assertEqual(login("43").status_code, 403)
            response = login()
            self.assertEqual(response.status_code, 200)
            bearer = {"Authorization": "Bearer " + response.json["access_token"]}
            self.assertEqual(client.get("/check", headers=bearer).status_code, 200)
            self.assertEqual(response.json["role"], "hr")
            self.assertEqual(client.get("/check", headers=bearer).text, "hr")
            self.assertEqual(client.get("/api/v1/hr/system", headers=bearer).status_code, 403)
            mongo.db.users.update_one({"_id": uid}, {"$set": {"role": "hr"}})
            self.assertNotEqual(client.get("/check", headers=bearer).status_code, 200)
            response = login()
            self.assertEqual(response.json["role"], "hr")
            bearer = {"Authorization": "Bearer " + response.json["access_token"]}
            self.assertEqual(client.get("/check", headers=bearer).text, "hr")
            for role in ["technical_admin", "user", "admin"]:
                mongo.db.users.update_one({"_id": uid}, {"$set": {"role": role, "blocked": role == "admin"}})
                self.assertEqual(login().status_code, 403)
                self.assertNotEqual(client.get("/check", headers=bearer).status_code, 200)
