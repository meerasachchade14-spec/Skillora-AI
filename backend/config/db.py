import logging
import threading
import time
from datetime import datetime

import pymongo
from django.conf import settings
from django.contrib.auth.hashers import make_password
from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

# Cached connection state (protected by _lock)
_lock = threading.Lock()
_mongo_client = None
_mongo_uri = None
_last_ping_at = 0.0
_admin_seeded_dbs = set()
_PING_INTERVAL_SECONDS = 15.0


class DatabaseConnectionError(Exception):
    """Raised when MongoDB is unreachable or fails a connectivity check."""


def reset_db_connection():
    """Closes and clears the cached MongoDB client so the next call reconnects."""
    global _mongo_client, _mongo_uri, _last_ping_at
    with _lock:
        if _mongo_client is not None:
            try:
                _mongo_client.close()
            except Exception:
                pass
        _mongo_client = None
        _mongo_uri = None
        _last_ping_at = 0.0


def _create_client(uri):
    client = pymongo.MongoClient(
        uri,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        socketTimeoutMS=20000,
        retryWrites=True,
        retryReads=True,
    )
    client.admin.command('ping')
    return client


def get_db():
    """
    Returns the MongoDB database instance, initializing or reconnecting
    automatically if the connection has not been opened or has dropped.
    """
    global _mongo_client, _mongo_uri, _last_ping_at

    uri = getattr(settings, 'MONGO_URI', 'mongodb://localhost:27017/')
    db_name = getattr(settings, 'MONGO_DB_NAME', 'skillora_ai')

    with _lock:
        now = time.monotonic()
        need_new_client = _mongo_client is None or _mongo_uri != uri

        if not need_new_client and (now - _last_ping_at) >= _PING_INTERVAL_SECONDS:
            try:
                _mongo_client.admin.command('ping')
                _last_ping_at = now
            except PyMongoError as exc:
                logger.warning("MongoDB ping failed; attempting reconnect: %s", exc)
                try:
                    _mongo_client.close()
                except Exception:
                    pass
                _mongo_client = None
                _mongo_uri = None
                need_new_client = True

        if need_new_client:
            try:
                logger.info("Connecting to MongoDB database '%s'...", db_name)
                if _mongo_client is not None:
                    try:
                        _mongo_client.close()
                    except Exception:
                        pass
                _mongo_client = _create_client(uri)
                _mongo_uri = uri
                _last_ping_at = time.monotonic()
                logger.info("Successfully connected to MongoDB.")
            except Exception as exc:
                _mongo_client = None
                _mongo_uri = None
                _last_ping_at = 0.0
                logger.error("Error connecting to MongoDB: %s", exc)
                raise DatabaseConnectionError(
                    "Unable to connect to MongoDB. Please ensure the MongoDB service is running."
                ) from exc

        db = _mongo_client[db_name]
        if db_name not in _admin_seeded_dbs:
            _ensure_admin_user(db)
            _admin_seeded_dbs.add(db_name)

        return db


def _ensure_admin_user(db):
    """Ensures that the default admin user exists in the database."""
    try:
        admin_email = getattr(settings, 'ADMIN_EMAIL', '') or 'meera.ldrp.7@gmail.com'
        admin_user = db.users.find_one({'email': admin_email})

        if not admin_user:
            logger.info("Admin user '%s' not found. Seeding initial admin...", admin_email)
            admin_doc = {
                'name': 'Admin Meera',
                'email': admin_email,
                'password': make_password('heyldrp'),
                'is_verified': True,
                'is_active': True,
                'role': 'Admin',
                'google_id': None,
                'github_id': None,
                'phone_number': None,
                'dob': None,
                'linkedin': '',
                'github': '',
                'bio': 'System Administrator',
                'education': {
                    'school': {'name': '', 'board': '', 'passing_year': '', 'percentage': ''},
                    'graduation': {'college': '', 'degree': '', 'branch': '', 'passing_year': '', 'cgpa_percentage': ''}
                },
                'experience': [],
                'projects': [],
                'skills': [],
                'resume': {},
                'certifications': [],
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            db.users.insert_one(admin_doc)
            logger.info("Successfully seeded default admin user.")
        elif admin_user.get('role') != 'Admin':
            logger.info("Ensuring user '%s' has 'Admin' role.", admin_email)
            db.users.update_one(
                {'_id': admin_user['_id']},
                {'$set': {'role': 'Admin', 'updated_at': datetime.utcnow()}}
            )
    except Exception as exc:
        logger.error("Failed to ensure admin user: %s", exc)


def check_db_connection(force=False):
    """
    Checks if MongoDB is accessible.
    When force=True, forces a fresh ping (and reconnects if needed).
    Returns True if connected, False otherwise.
    """
    global _last_ping_at
    try:
        if force:
            with _lock:
                _last_ping_at = 0.0
        db = get_db()
        db.command('ping')
        return True
    except Exception:
        return False
