"""
AI ERP Assistant — Faculty Tool
================================
Handles faculty profile, directory queries, and course-instructor mapping via SQL.
"""

from typing import Any, Dict
from db.connection import execute_query
from .base import BaseTool
import logging

logger = logging.getLogger("erp-assistant")


class FacultyTool(BaseTool):
    name = "FacultyTool"
    description = (
        "Fetches faculty profiles, email addresses, directory info, and course instructors. "
        "Use this tool when the user asks for faculty email, who teaches a course, "
        "or searches for a professor/lecturer by name."
    )

    parameters = {
        "action": "One of: 'profile', 'workload', 'search', 'by_course'",
        "employee_code": "Faculty Employee Code (optional)",
        "name": "Faculty Name e.g. Raghav, Dr. Raghav Sharma (optional)",
        "department": "Department Name or Code (optional)",
        "course_code": "Course Code e.g. CS601 (optional, used with action='by_course')",
        "course_name": "Course Name e.g. 'Machine Learning' (optional, used with action='by_course')",
    }

    def execute(self, params: Dict[str, Any]) -> Any:
        action = params.get("action", "search")
        employee_code = params.get("employee_code")
        name = params.get("name")
        department = params.get("department")

        logger.info(f"FacultyTool executing action: {action} with params: {params}")

        if action == "profile":
            target = employee_code or name
            if not target:
                return {"error": "Missing 'employee_code' or 'name' parameter for profile"}

            sql = """
                SELECT f.employee_code, f.name AS faculty_name, f.email, f.phone,
                       f.designation, d.department_name, d.department_code, f.joining_date, f.status
                FROM faculty f
                LEFT JOIN departments d ON f.department_fk = d.id
                WHERE f.employee_code = %s OR f.name = %s OR f.name LIKE %s
                LIMIT 5
            """
            results = execute_query(sql, (target, target, f"%{target}%"))

            if not results:
                return {"message": f"No faculty found matching '{target}'.", "found": False}

            if len(results) == 1:
                return {
                    "profile": results[0],
                    "faculty_name": results[0]["faculty_name"],
                    "email": results[0]["email"],
                    "employee_code": results[0]["employee_code"],
                    "designation": results[0]["designation"],
                    "department_name": results[0]["department_name"]
                }

            return {
                "results": results,
                "total_matches": len(results)
            }

        elif action == "workload":
            target = employee_code or name
            if not target:
                return {"error": "Missing 'employee_code' parameter for workload"}
            sql = "SELECT * FROM vw_faculty_workload WHERE employee_code = %s OR faculty_name LIKE %s"
            results = execute_query(sql, (target, f"%{target}%"))
            return {"workload": results[0] if results else None}

        elif action == "search":
            sql = """
                SELECT f.employee_code, f.name AS faculty_name, f.email, f.phone,
                       f.designation, d.department_name, d.department_code
                FROM faculty f
                LEFT JOIN departments d ON f.department_fk = d.id
                WHERE 1=1
            """
            sql_params = []

            target_name = name or employee_code
            if target_name:
                sql += " AND (f.name LIKE %s OR f.employee_code LIKE %s)"
                sql_params.extend([f"%{target_name}%", f"%{target_name}%"])

            if department:
                sql += " AND (d.department_name LIKE %s OR d.department_code = %s)"
                sql_params.extend([f"%{department}%", department.upper()])

            sql += " LIMIT 20"
            results = execute_query(sql, tuple(sql_params))

            if not results:
                return {"message": f"No faculty members found matching '{target_name or department or 'criteria'}'.", "results": []}

            if len(results) == 1:
                return {
                    "profile": results[0],
                    "results": results,
                    "faculty_name": results[0]["faculty_name"],
                    "email": results[0]["email"],
                    "employee_code": results[0]["employee_code"],
                    "designation": results[0]["designation"],
                    "department_name": results[0]["department_name"]
                }

            return {"results": results, "total_matches": len(results)}

        elif action == "by_course":
            course_code = params.get("course_code")
            course_name = params.get("course_name")
            target = course_code or course_name

            if not target:
                return {"error": "Provide 'course_code' or 'course_name' for by_course action"}

            from .utils import resolve_course
            resolved_code, resolved_name = resolve_course(target)
            if resolved_code:
                course_code = resolved_code
            elif resolved_name:
                course_code = resolved_name

            sql = """
                SELECT DISTINCT t.employee_code, t.faculty_name, f.email, f.phone,
                       f.designation, t.department_name, t.course_name, t.course_code
                FROM vw_timetable_summary t
                LEFT JOIN faculty f ON t.employee_code = f.employee_code
                WHERE t.course_code = %s
                LIMIT 5
            """
            results = execute_query(sql, (course_code,))

            if not results:
                # Support schema views/mocks that provide faculty assignments via vw_faculty_dashboard
                dash_sql = "SELECT * FROM vw_faculty_dashboard WHERE 1=1"
                try:
                    dash_results = execute_query(dash_sql)
                    if dash_results:
                        filtered = [
                            r for r in dash_results
                            if r.get("course_code") == course_code
                            or str(r.get("course_name", "")).lower() == str(target).lower()
                        ]
                        results = filtered if filtered else dash_results
                except Exception:
                    pass

            if not results:
                course_info = execute_query(
                    "SELECT course_code, course_name FROM courses WHERE course_code = %s LIMIT 1",
                    (course_code,)
                )
                if course_info:
                    course_name_display = course_info[0].get("course_name") or course_code
                    return {
                        "message": f"Course '{course_name_display}' ({course_code}) exists, but no instructor assignment is in the timetable.",
                        "course_code": course_code,
                        "found": False,
                    }
                return {
                    "message": f"No course or faculty found for '{target}'.",
                    "found": False,
                }

            return {
                "course_code": course_code,
                "faculty": results,
                "found": True,
            }

        else:
            return {"error": f"Unknown action: {action}"}
