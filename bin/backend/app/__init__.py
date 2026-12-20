import logging
from flask import Flask
from flask_cors import CORS
from flask_pymongo import PyMongo
from dotenv import load_dotenv

from app.config import Config
from app.extensions import jwt
from app.errors import register_error_handlers
from app.swagger import init_swagger
from app.services.timesheet_service import TimesheetService
from app.routes.timesheet_routes import register_timesheet_routes
from app.repositories.log_repository import LogRepository
from app.repositories.user_repository import UserRepository
from app.repositories.badge_repository import BadgeRepository
from app.repositories.settings_repository import SettingsRepository

from app.services.auth_service import AuthService
from app.services.user_service import UserService
from app.services.badge_service import BadgeService
from app.services.dashboard_service import DashboardService
from app.services.index_service import IndexService
from app.services.log_service import LogService
from app.services.settings_service import SettingsService

from app.routes.auth_routes import register_auth_routes
from app.routes.user_routes import register_user_routes
from app.routes.badge_routes import register_badge_routes
from app.routes.dashboard_routes import register_dashboard_routes
from app.routes.health_routes import register_health_routes
from app.routes.log_routes import register_log_routes
from app.routes.settings_routes import register_settings_routes
load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    CORS(app, resources={r"/*": {"origins": Config.get_cors_origins()}})
    jwt.init_app(app)
    init_swagger(app)

    mongo = PyMongo(app)
    from app.hr.service import HRService
    from app.hr.routes import register_hr_routes, register_hr_errors
    hr_service = HRService(mongo.db)
    hr_service.initialize_defaults()
    hr_service.initialize_simple_mode()
    app.extensions['hr_service'] = hr_service
    app.register_blueprint(register_hr_routes(hr_service, Config.API_PREFIX))
    register_hr_errors(app)
    from app.loxone_sync.service import SyncService
    from app.loxone_sync.routes import routes as sync_routes
    sync_service = SyncService(mongo.db, hr_service)
    app.extensions['loxone_sync'] = sync_service
    app.register_blueprint(sync_routes(sync_service, Config.API_PREFIX))

    log_repository = LogRepository(mongo)
    user_repository = UserRepository(mongo)
    from app.services.employee_provisioning import EmployeeProvisioning
    app.extensions['employee_provisioning']=EmployeeProvisioning(mongo.db,hr_service)
    badge_repository = BadgeRepository(mongo)
    settings_repository = SettingsRepository(mongo)

    from app.portal_admin import valid_portal_claims

    @jwt.token_verification_loader
    def check_portal_admin(_header, claims):
        return valid_portal_claims(user_repository, claims)

    auth_service = AuthService(user_repository, log_repository)
    user_service = UserService(user_repository, badge_repository, log_repository)
    badge_service = BadgeService(badge_repository, user_repository, log_repository)
    index_service = IndexService(user_repository, badge_repository, log_repository)
    timesheet_service = TimesheetService(badge_repository)
    dashboard_service = DashboardService(badge_repository, user_repository, timesheet_service, log_repository)
    log_service = LogService(log_repository)
    settings_service = SettingsService(settings_repository, log_repository)

    app.register_blueprint(register_auth_routes(auth_service, Config.API_PREFIX))
    app.register_blueprint(register_user_routes(user_service, Config.API_PREFIX))
    app.register_blueprint(register_badge_routes(badge_service, Config.API_PREFIX))
    app.register_blueprint(register_dashboard_routes(dashboard_service, Config.API_PREFIX))
    app.register_blueprint(register_health_routes(mongo, Config.API_PREFIX))
    app.register_blueprint(register_timesheet_routes(timesheet_service, Config.API_PREFIX))
    app.register_blueprint(register_log_routes(log_service, Config.API_PREFIX))
    app.register_blueprint(register_settings_routes(settings_service, Config.API_PREFIX))
    register_error_handlers(app)

    auth_service.create_default_admin()
    index_service.create_indexes()
    settings_repository.create_indexes()

    logger.info("Application created successfully")
    return app
