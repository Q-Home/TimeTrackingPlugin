from flask import Blueprint, current_app, request
from app.hr.routes import principal
from app.hr.service import HRError

from app.decorators.permissions import admin_required


def register_settings_routes(settings_service, api_prefix):
    settings_bp = Blueprint("settings", __name__)

    @settings_bp.route(f"{api_prefix}/settings/branding", methods=["GET"])
    def get_branding():
        return settings_service.get_branding()

    @settings_bp.route(f"{api_prefix}/settings/branding", methods=["PUT"])
    @admin_required
    def update_branding():
        return settings_service.update_branding(request.get_json() or {})

    @settings_bp.route(f"{api_prefix}/settings/badge-input", methods=["GET", "PUT"])
    @admin_required
    def badge_input():
        hr = current_app.extensions['hr_service']
        before = hr.state()
        mode = before.get('badge_input', 'separate')
        if request.method == 'PUT':
            data = request.get_json()
            if not isinstance(data, dict) or data.get('mode') not in ('separate', 'toggle'):
                raise HRError('Kies een geldige invoermodus.')
            if data['mode'] != mode:
                from copy import deepcopy
                state = deepcopy(before)
                state['badge_input'] = data['mode']
                hr.audit(state, principal()['id'], 'badge_input', mode, data['mode'],
                         'Invoer van nieuwe badgeregistraties gewijzigd')
                hr.commit(before, state)
                mode = data['mode']
        return {'mode': mode}

    return settings_bp
