import logging

from pymongo.errors import ConnectionFailure, PyMongoError, ServerSelectionTimeoutError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from config.db import DatabaseConnectionError, reset_db_connection

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    """
    Translates MongoDB / database connection failures into clean 503 JSON
    responses instead of unhandled 500 HTML error pages.
    """
    response = exception_handler(exc, context)
    if response is not None:
        return response

    if isinstance(exc, (DatabaseConnectionError, ConnectionFailure, ServerSelectionTimeoutError, PyMongoError)):
        logger.error("Database error in %s: %s", context.get('view'), exc)
        if isinstance(exc, (DatabaseConnectionError, ConnectionFailure, ServerSelectionTimeoutError)):
            reset_db_connection()
        return Response(
            {
                "error": "Database service is temporarily unavailable. Please ensure MongoDB is running and try again."
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return None
