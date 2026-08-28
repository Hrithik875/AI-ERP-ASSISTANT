"""
AI ERP Assistant — Student Tool
=================================
Handles student profile and directory queries via parameterized SQL.
"""

from typing import Any, Dict
from db.connection import execute_query
from .base import BaseTool
import logging

logger = logging.getLogger("erp-assistant")


class StudentTool(BaseTool):
    name = "StudentTool"
    description = "Fetches student profiles, USNs, and directory info."

    parameters = {
        "action": "One of: 'profile', 'search'",
        "usn": "Student USN (optional)",
        "name": "Student Name (optional)",
        "department": "Department Code e.g. CS, IS (optional)",
        "semester": "Semester (optional)"
    }

    def execute(self, params: Dict[str, Any]) -> Any:
        action = params.get("action", "search")
        usn = params.get("usn")
        name = params.get("name")
        department = params.get("department")
        semester = params.get("semester")

        logger.info(f"StudentTool executing action: {action} with params: {params}")

        if action == "profile":
            target = usn or name
            if not target:
                return {"error": "Missing 'usn' or 'name' parameter for profile"}

            sql = """
                SELECT usn, student_name, email, phone, department_name, department_code, semester, section, cgpa, status
                FROM vw_student_profile
                WHERE usn = %s OR student_name = %s OR student_name LIKE %s
                LIMIT 5
            """
            results = execute_query(sql, (target, target, f"%{target}%"))

            if not results:
                return {"message": f"No student found for: {target}", "found": False}

            if len(results) == 1:
                return {
                    "profile": results[0],
                    "student_name": results[0]["student_name"],
                    "usn": results[0]["usn"],
                    "email": results[0]["email"]
                }
            return {
                "results": results,
                "total_matches": len(results),
                "summary": f"Found {len(results)} student(s) matching '{target}'."
            }

        elif action == "search":
            sql = """
                SELECT usn, student_name, email, department_code, department_name, semester, section, cgpa
                FROM vw_student_profile
                WHERE 1=1
            """
            sql_params = []

            target_name = name or usn
            if target_name:
                sql += " AND (student_name LIKE %s OR usn LIKE %s)"
                sql_params.extend([f"%{target_name}%", f"%{target_name}%"])

            if department:
                sql += " AND (department_code = %s OR department_name LIKE %s)"
                sql_params.extend([department.upper(), f"%{department}%"])

            if semester:
                sql += " AND semester = %s"
                sql_params.append(semester)

            sql += " LIMIT 20"

            results = execute_query(sql, tuple(sql_params))

            if not results:
                return {"message": f"No students found matching '{target_name or department or 'criteria'}'.", "results": []}

            if len(results) == 1:
                return {
                    "profile": results[0],
                    "results": results,
                    "student_name": results[0]["student_name"],
                    "usn": results[0]["usn"],
                    "email": results[0]["email"]
                }

            return {
                "results": results,
                "total_matches": len(results)
            }

        else:
            return {"error": f"Unknown action: {action}"}
