"""
AI ERP Assistant — Tool Utilities & Course Resolver
===================================================
Robust course code & name resolution with support for abbreviations and fuzzy matching.
"""

from typing import Optional, Tuple
from db.connection import execute_query
import logging

logger = logging.getLogger("erp-assistant")

# Common academic course abbreviations mapped to known course codes
COURSE_ACRONYMS = {
    "ML": "CS601",
    "MACHINE LEARNING": "CS601",
    "CN": "CS602",
    "NETWORKS": "CS602",
    "COMPUTER NETWORKS": "CS602",
    "DBMS": "CS603",
    "DATABASE": "CS603",
    "DATABASES": "CS603",
    "DATABASE MANAGEMENT": "CS603",
    "OS": "CS604",
    "OPERATING SYSTEMS": "CS604",
    "OPERATING SYSTEM": "CS604",
    "DSA": "CS501",
    "DATA STRUCTURES": "CS501",
    "DATA STRUCTURES & ALGORITHMS": "CS501",
    "TOC": "CS502",
    "THEORY OF COMPUTATION": "CS502",
    "OOP": "CS401",
    "OOPS": "CS401",
    "OBJECT ORIENTED PROGRAMMING": "CS401",
    "DISCRETE MATH": "CS301",
    "DISCRETE MATHEMATICS": "CS301",
    "INFOSEC": "IS601",
    "SECURITY": "IS601",
    "INFORMATION SECURITY": "IS601",
    "CLOUD": "IS602",
    "CLOUD COMPUTING": "IS602",
    "BIG DATA": "IS603",
    "BIG DATA ANALYTICS": "IS603",
    "SOFTWARE TESTING": "IS604",
    "WEB TECH": "IS501",
    "WEB TECHNOLOGIES": "IS501",
    "COMPUTER GRAPHICS": "IS502",
    "GRAPHICS": "IS502",
    "JAVA": "IS401",
    "JAVA PROGRAMMING": "IS401",
    "DIGITAL LOGIC": "IS301",
    "DIGITAL LOGIC DESIGN": "IS301",
    "VLSI": "EC601",
    "VLSI DESIGN": "EC601",
    "DSP": "EC602",
    "DIGITAL SIGNAL PROCESSING": "EC602",
    "EMBEDDED": "EC603",
    "EMBEDDED SYSTEMS": "EC603",
    "CONTROL SYSTEMS": "EC604",
    "ANALOG ELECTRONICS": "EC501",
    "MICROPROCESSORS": "EC502",
    "NETWORK ANALYSIS": "EC401",
    "ELECTRONIC DEVICES": "EC301",
    "FEA": "ME601",
    "FINITE ELEMENT ANALYSIS": "ME601",
    "HEAT TRANSFER": "ME602",
    "MACHINE DESIGN": "ME603",
    "MANUFACTURING TECHNOLOGY": "ME604",
    "FLUID MECHANICS": "ME501",
    "THERMODYNAMICS": "ME502",
    "STRENGTH OF MATERIALS": "ME401",
    "SOM": "ME401",
    "ENGINEERING MECHANICS": "ME301",
    "STRUCTURAL ANALYSIS": "CV601",
    "GEOTECHNICAL": "CV602",
    "GEOTECHNICAL ENGINEERING": "CV602",
    "TRANSPORTATION": "CV603",
    "TRANSPORTATION ENGINEERING": "CV603",
    "ENVIRONMENTAL": "CV604",
    "ENVIRONMENTAL ENGINEERING": "CV604",
    "SURVEYING": "CV501",
    "BUILDING MATERIALS": "CV502",
    "HYDRAULICS": "CV401",
    "ENGINEERING DRAWING": "CV301",
}


def resolve_course(identifier: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Resolve any course identifier (code, name, or acronym) to (course_code, course_name).
    
    Examples:
        resolve_course("ML") -> ("CS601", "Machine Learning")
        resolve_course("Machine Learning") -> ("CS601", "Machine Learning")
        resolve_course("CS601") -> ("CS601", "Machine Learning")
        resolve_course("Computer Networks") -> ("CS602", "Computer Networks")
    """
    if not identifier:
        return None, None

    clean = identifier.strip()
    upper = clean.upper()

    # 1. Check known acronyms dictionary first
    if upper in COURSE_ACRONYMS:
        target_code = COURSE_ACRONYMS[upper]
        rows = execute_query(
            "SELECT course_code, course_name FROM courses WHERE course_code = %s LIMIT 1",
            (target_code,)
        )
        if rows:
            return rows[0]["course_code"], rows[0]["course_name"]

    # 2. Check exact match on course_code
    rows = execute_query(
        "SELECT course_code, course_name FROM courses WHERE UPPER(course_code) = %s LIMIT 1",
        (upper,)
    )
    if rows:
        return rows[0]["course_code"], rows[0]["course_name"]

    # 3. Check exact match on course_name (case-insensitive)
    rows = execute_query(
        "SELECT course_code, course_name FROM courses WHERE LOWER(course_name) = %s LIMIT 1",
        (clean.lower(),)
    )
    if rows:
        return rows[0]["course_code"], rows[0]["course_name"]

    # 4. Check LIKE match on course_name
    rows = execute_query(
        "SELECT course_code, course_name FROM courses WHERE LOWER(course_name) LIKE %s LIMIT 1",
        (f"%{clean.lower()}%",)
    )
    if rows:
        return rows[0]["course_code"], rows[0]["course_name"]

    # 5. Check LIKE match on course_code
    rows = execute_query(
        "SELECT course_code, course_name FROM courses WHERE UPPER(course_code) LIKE %s LIMIT 1",
        (f"%{upper}%",)
    )
    if rows:
        return rows[0]["course_code"], rows[0]["course_name"]

    return clean, clean
