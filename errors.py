"""
Centralized error response helpers.

Error codes allowed by the assignment contract:
  forbidden          -> HTTP 403
  not_found          -> HTTP 404
  invalid_request    -> HTTP 400 / 422
  needs_clarification -> HTTP 400
"""

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from typing import Any


# Standard error body helpers

def error_body(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def success_body(data: Any) -> dict:
    return {"ok": True, "data": data}


# HTTP error responses as JSONResponse (use inside route handlers)

def forbidden(message: str = "You do not have permission to access this resource.") -> JSONResponse:
    return JSONResponse(status_code=403, content=error_body("forbidden", message))


def not_found(message: str = "The requested resource was not found.") -> JSONResponse:
    return JSONResponse(status_code=404, content=error_body("not_found", message))


def invalid_request(message: str = "The request is invalid.") -> JSONResponse:
    return JSONResponse(status_code=400, content=error_body("invalid_request", message))


def needs_clarification(message: str = "Please provide more information.") -> JSONResponse:
    return JSONResponse(status_code=400, content=error_body("needs_clarification", message))


def success(data: Any) -> JSONResponse:
    return JSONResponse(status_code=200, content=success_body(data))
