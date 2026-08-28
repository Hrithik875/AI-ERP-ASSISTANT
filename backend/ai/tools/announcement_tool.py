"""
AI ERP Assistant — Announcement Tool
====================================
Fetches recent campus notices, circulars, and departmental announcements.
"""

from typing import Any, Dict
from db.connection import execute_query
from .base import BaseTool
import logging

logger = logging.getLogger("erp-assistant")


class AnnouncementTool(BaseTool):
    name = "AnnouncementTool"
    description = "Fetches recent campus notices, circulars, and announcements."

    parameters = {
        "action": "One of: 'recent' (latest announcements), 'department' (filter by department)",
        "department": "Department Name (optional)",
        "limit": "Number of announcements to return (optional, default 5)"
    }

    def execute(self, params: Dict[str, Any]) -> Any:
        action = params.get("action", "recent")
        department = params.get("department")
        limit = params.get("limit", 5)

        try:
            limit_int = int(limit)
        except (ValueError, TypeError):
            limit_int = 5

        logger.info(f"AnnouncementTool executing action: {action} with params: {params}")

        sql = """
            SELECT title, content, department, priority, published_at, expires_at
            FROM announcements
            WHERE is_active = 1
        """
        sql_params = []

        if department:
            sql += " AND (department LIKE %s OR department = %s)"
            sql_params.extend([f"%{department}%", department])

        sql += " ORDER BY published_at DESC LIMIT %s"
        sql_params.append(limit_int)

        results = execute_query(sql, tuple(sql_params))

        if not results:
            return {"message": "No active announcements found.", "announcements": []}

        return {
            "announcements": results,
            "total_count": len(results),
            "summary": f"Found {len(results)} recent announcement(s)."
        }
