"""Server-to-server exchange. The identity map belongs to this installation."""
import hmac
import json
import os
import re
from datetime import timedelta

from flask import jsonify, request
from flask_jwt_extended import create_access_token

from app.constants.roles import Roles


def mapped_hr(repository, subject):
    if not isinstance(subject, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", subject):
        return None
    try:
        mapping = json.loads(os.getenv("QTIME_ADMIN_MAP", ""))
    except ValueError:
        return None
    if not isinstance(mapping, dict):
        return None
    uid = mapping.get(subject)
    if not isinstance(uid, str) or not re.fullmatch("[0-9a-f]{24}", uid):
        return None
    if list(mapping.values()).count(uid) != 1:
        return None
    user = repository.find_by_id(uid)
    if user and user.get("role") in (Roles.ADMIN, Roles.HR) and not user.get("blocked"):
        return user
    return None


def valid_portal_claims(repository, claims):
    if "portal_subject" not in claims:
        return True
    user = mapped_hr(repository, claims["portal_subject"])
    return bool(user and str(user["_id"]) == claims.get("employee_id")
                and user["username"] == claims.get("sub") and claims.get("role") == Roles.HR
                and user["role"] == claims.get("mapped_role"))


def exchange(auth):
    key = os.getenv("QTIME_SSO_TOKEN", "")
    supplied = request.headers.get("X-QTime-SSO", "")
    forbidden = (jsonify(error="Forbidden"), 403, {"Cache-Control": "no-store"})
    if (len(key) < 32 or key in (os.getenv("QTIME_USAGE_TOKEN"), os.getenv("INTERNAL_API_KEY"))
            or not hmac.compare_digest(key.encode(), supplied.encode())):
        return forbidden
    data = request.get_json(silent=True)
    subject = data.get("subject") if isinstance(data, dict) else None
    user = mapped_hr(auth.user_repository, subject)
    if not user:
        return forbidden
    token = create_access_token(
        identity=user["username"], expires_delta=timedelta(seconds=105),
        additional_claims={"role": Roles.HR, "mapped_role": user["role"], "employee_id": str(user["_id"]),
                           "email": user.get("email", ""), "portal_subject": subject})
    if not data.get("renew"):
        auth.log_repository.info(f"Q-Portal admin {subject} signed in with HR rights as {user['username']}")
    return jsonify(role=Roles.HR, username=user["username"], access_token=token), 200, {"Cache-Control": "no-store"}
