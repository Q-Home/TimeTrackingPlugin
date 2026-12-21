from bson.objectid import ObjectId
from datetime import datetime
from app.models.badge import Badge
from app.hr.service import HRError
from app.validators.badge_validator import BadgeValidator
from app.utils.response import success_response, error_response
from app.utils.date_helper import DateHelper


class BadgeService:
    def __init__(self, badge_repository, user_repository, log_repository):
        self.badge_repository = badge_repository
        self.user_repository = user_repository
        self.log_repository = log_repository

    def _normalize_badge_code(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return str(value)

    def _resolve_badge_code(self, data):
        badge_code = self._normalize_badge_code(data.get("badge_code"))
        if badge_code:
            return badge_code

        username = (data.get("username") or "").strip()
        external_user_id = (data.get("user_id") or "").strip()
        user = None

        if username:
            user = self.user_repository.find_by_username(username)

        if not user and external_user_id:
            user = self.user_repository.find_by_external_user_id(external_user_id)

        if not user:
            return None

        fallback_badge_code = self._normalize_badge_code(user.get("badge_code"))
        if fallback_badge_code:
            self.log_repository.info(
                f"Resolved missing badge_code for user '{username or external_user_id}' to '{fallback_badge_code}'"
            )
        return fallback_badge_code

    def _build_badge_query(self, source):
        query = {}
        filters_applied = {}

        start_date = source.get("start_date")
        end_date = source.get("end_date")
        month = source.get("month")
        day = source.get("day")
        badge_code = source.get("badge_code")
        user = source.get("user")

        if start_date or end_date:
            date_query = {}
            if start_date:
                date_query["$gte"] = DateHelper.parse_iso_date(start_date)
                filters_applied["start_date"] = start_date
            if end_date:
                date_query["$lte"] = DateHelper.parse_iso_date(end_date)
                filters_applied["end_date"] = end_date
            query["timestamp"] = date_query

        if month:
            month_int = int(month)
            if not 1 <= month_int <= 12:
                raise ValueError("Month must be between 1 and 12")
            query["$expr"] = {"$eq": [{"$month": "$timestamp"}, month_int]}
            filters_applied["month"] = month

        if day:
            day_int = int(day)
            if not 1 <= day_int <= 31:
                raise ValueError("Day must be between 1 and 31")
            if "$expr" in query:
                existing_expr = query["$expr"]
                query["$expr"] = {
                    "$and": [
                        existing_expr,
                        {"$eq": [{"$dayOfMonth": "$timestamp"}, day_int]}
                    ]
                }
            else:
                query["$expr"] = {"$eq": [{"$dayOfMonth": "$timestamp"}, day_int]}
            filters_applied["day"] = day

        if badge_code:
            query["badge_code"] = {"$regex": badge_code, "$options": "i"}
            filters_applied["badge_code"] = badge_code

        if user:
            query["$or"] = [
                {"username": {"$regex": user, "$options": "i"}},
                {"user_id": {"$regex": user, "$options": "i"}},
                {"first_name": {"$regex": user, "$options": "i"}},
                {"last_name": {"$regex": user, "$options": "i"}},
            ]
            filters_applied["user"] = user

        return query, filters_applied

    def get_badges(self, args):
        try:
            page, limit, validation_error = BadgeValidator.validate_pagination(
                args.get("page", 1),
                args.get("limit", 50)
            )
            if validation_error:
                return validation_error

            query, filters_applied = self._build_badge_query(args)
            from app.hr.routes import principal, HR_ROLES
            from flask import current_app
            actor = principal()
            if actor['role'] not in HR_ROLES:
                hr = current_app.extensions['hr_service']
                allowed = [e['_id'] for e in self.badge_repository.mongo.db.badge_logs.find({}) if hr.resolve(e) == actor['id']]
                query = {'$and': [query, {'_id': {'$in': allowed}}]}

            total_count = self.badge_repository.count_badges(query)
            skip = (page - 1) * limit
            cursor = self.badge_repository.find_badges(query, skip, limit)

            badges = []
            for badge_doc in cursor:
                badge = Badge.from_mongo(badge_doc)
                badges.append(badge.to_dict())

            total_pages = (total_count + limit - 1) // limit

            return success_response({
                "badges": badges,
                "pagination": {
                    "current_page": page,
                    "total_pages": total_pages,
                    "total_count": total_count,
                    "page_size": limit,
                    "has_next": page < total_pages,
                    "has_prev": page > 1
                },
                "filters_applied": filters_applied
            }, "Badges retrieved successfully")

        except ValueError as e:
            return error_response(str(e), 400)
        except Exception as e:
            self.log_repository.error(f"Error retrieving badge logs: {e}")
            return error_response(str(e), 500)

    def get_badge_by_id(self, badge_id):
        try:
            badge_doc = self.badge_repository.find_badge_by_id(badge_id)
            if not badge_doc:
                return error_response("Badge log not found", 404)

            from app.hr.routes import principal, HR_ROLES
            from flask import current_app
            actor = principal()
            if actor['role'] not in HR_ROLES and current_app.extensions['hr_service'].resolve(badge_doc) != actor['id']:
                return error_response('Je kunt alleen je eigen registraties bekijken.', 403)
            badge = Badge.from_mongo(badge_doc)
            return success_response(badge.to_dict(), "Badge retrieved successfully")

        except Exception as e:
            self.log_repository.error(f"Error retrieving badge {badge_id}: {e}")
            return error_response("Invalid badge ID or internal error", 400)

    def create_badge_log(self, data):
        if not isinstance(data,dict):return error_response('Verstuur een geldige registratie.',400)
        validation = BadgeValidator.validate_create_badge(data)
        if validation:
            return validation

        try:
            from flask import current_app
            from app.decorators.internal_request import is_trusted_internal_request
            from app.services.employee_provisioning import EmployeeProvisioning
            data=EmployeeProvisioning.normalize(data)
            timestamp = self._parse_optional_datetime(data.get("timestamp"))
            created_at = self._parse_optional_datetime(data.get("created_at"))
            updated_at = self._parse_optional_datetime(data.get("updated_at"))

            badge = Badge(
                badge_code=self._resolve_badge_code(data),
                action=data.get("action", "SCAN"),
                username=data.get("username", ""),
                user_id=data.get("user_id", ""),
                first_name=data.get("first_name", ""),
                last_name=data.get("last_name", ""),
                location=data.get("location", ""),
                device_id=data.get("device_id", ""),
                raw_data=data.get("raw_data", {}),
                processed=False,
                timestamp=timestamp,
                created_at=created_at,
                updated_at=updated_at,
            )

            record=badge.to_mongo_dict()
            provisioning={'status':'not_requested','user':None}
            if is_trusted_internal_request():
                provisioning=current_app.extensions['employee_provisioning'].ensure(data)
                if provisioning['user']:record['employee_id']=str(provisioning['user']['_id'])
                if provisioning['status']=='identity_conflict':
                    record['provisioning_conflict']=provisioning['identity_key']
                    self.log_repository.warning('Loxone-medewerkerkoppeling vereist controle; bronregistratie blijft bewaard.')
            result = self.badge_repository.insert_badge(record)
            badge.action = record['action']
            badge.raw_data = record['raw_data']
            self.log_repository.info(f"Badge log created: {badge.badge_code} - {badge.action}")

            return success_response({
                **badge.to_dict(),
                'id':str(result.inserted_id),'employee_id':record.get('employee_id'),
                'provisioning_status':provisioning['status']
            }, "Badge log created successfully", 201)

        except ValueError as e:
            return error_response(str(e), 400)
        except HRError:
            raise
        except Exception as e:
            self.log_repository.error(f"Error creating badge log: {e}")
            return error_response(str(e), 500)

    def update_badge_log(self, badge_id, data):
        try:
            update_fields = {}
            updatable_fields = [
                "processed", "username", "user_id",
                "first_name", "last_name", "action", "location", "device_id"
            ]

            for field in updatable_fields:
                if field in data:
                    if field == "action":
                        update_fields[field] = str(data[field]).upper()
                    else:
                        update_fields[field] = data[field]

            if "timestamp" in data:
                update_fields["timestamp"] = self._parse_optional_datetime(data.get("timestamp"))

            if not update_fields:
                return error_response("No valid fields to update", 400)

            update_fields["updated_at"] = DateHelper.utc_now()

            result = self.badge_repository.update_badge(badge_id, update_fields)
            if result.matched_count == 0:
                return error_response("Badge log not found", 404)

            self.log_repository.info(f"Badge log updated: {badge_id}")
            return success_response(None, "Badge log updated successfully")

        except Exception as e:
            self.log_repository.error(f"Error updating badge log {badge_id}: {e}")
            return error_response("Invalid badge ID or internal error", 400)

    def _parse_optional_datetime(self, value):
        if value in (None, ""):
            return None
        if isinstance(value, datetime):
            return DateHelper.to_utc_naive(value)
        parsed = DateHelper.parse_iso_date(str(value))
        return DateHelper.to_utc_naive(parsed)

    def delete_badge_log(self, badge_id):
        try:
            result = self.badge_repository.delete_badge(badge_id)
            if result.deleted_count == 0:
                return error_response("Badge log not found", 404)

            self.log_repository.info(f"Badge log deleted: {badge_id}")
            return success_response(None, "Badge log deleted successfully")

        except Exception as e:
            self.log_repository.error(f"Error deleting badge log {badge_id}: {e}")
            return error_response("Invalid badge ID or internal error", 400)

    def bulk_mark_processed(self, data):
        try:
            badge_ids = data.get("badge_ids", [])
            if not badge_ids:
                return error_response("badge_ids array is required", 400)

            object_ids = [ObjectId(bid) for bid in badge_ids]
            update_fields = {
                "processed": True,
                "updated_at": DateHelper.utc_now()
            }

            result = self.badge_repository.bulk_mark_processed(object_ids, update_fields)
            self.log_repository.info(f"Bulk marked {result.modified_count} badge logs")

            return success_response({
                "modified_count": result.modified_count
            }, f"Marked {result.modified_count} badge logs as processed")

        except Exception as e:
            self.log_repository.error(f"Error in bulk mark processed: {e}")
            return error_response("Invalid badge ID array or internal error", 400)
