from decimal import Decimal
from typing import Dict, Any
from apps.attendances.selectors import get_student_attendance_summary


def fetch_student_attendance_metrics(student, academic_year=None) -> Dict[str, Any]:
    """
    Reuses get_student_attendance_summary from attendances.selectors to compute
    attendance percentage, present days, absent days, and late days.
    """
    if not student:
        return {
            'attendance_percentage': Decimal("100.00"),
            'total_days': 0,
            'present_days': 0,
            'absent_days': 0,
            'late_days': 0,
        }

    summary = get_student_attendance_summary(student)
    total = summary['total'] or 0
    present = summary['present'] or 0
    late = summary['late'] or 0
    absent = summary['absent'] or 0

    if total == 0:
        return {
            'attendance_percentage': Decimal("100.00"),
            'total_days': 0,
            'present_days': 0,
            'absent_days': 0,
            'late_days': 0,
        }

    # Weight: Present = 1.0, Late = 0.5
    effective_present = Decimal(str(present)) + (Decimal(str(late)) * Decimal("0.5"))
    att_pct = (effective_present / Decimal(str(total))) * Decimal("100.00")

    return {
        'attendance_percentage': round(att_pct, 2),
        'total_days': total,
        'present_days': present,
        'absent_days': absent,
        'late_days': late,
    }
