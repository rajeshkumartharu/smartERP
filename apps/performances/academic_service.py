from decimal import Decimal
from typing import Dict, Any
from django.db.models import Avg, Q
from apps.academics.models import MarkEntry


def fetch_student_academic_metrics(student, academic_year) -> Dict[str, Any]:
    """
    Fetches published MarkEntry records for a student in a specific academic year
    and computes summarized academic metrics.
    """
    if not student or not academic_year:
        return {
            'overall_gpa': Decimal("0.00"),
            'academic_average': Decimal("0.00"),
            'total_exams': 0,
            'failed_subjects_count': 0,
        }

    published_marks = MarkEntry.objects.filter(
        student=student,
        academic_year=academic_year,
        status='published'
    )

    if not published_marks.exists():
        return {
            'overall_gpa': Decimal("0.00"),
            'academic_average': Decimal("0.00"),
            'total_exams': 0,
            'failed_subjects_count': 0,
        }

    total_exams = published_marks.count()
    avg_percentage = published_marks.aggregate(avg=Avg('percentage'))['avg'] or Decimal("0.00")
    avg_gpa = published_marks.aggregate(avg=Avg('gpa'))['avg'] or Decimal("0.00")

    # Count failed subjects (< 35% or grade 'F')
    failed_count = published_marks.filter(
        Q(percentage__lt=Decimal("35.00")) | Q(grade='F')
    ).count()

    return {
        'overall_gpa': round(Decimal(str(avg_gpa)), 2),
        'academic_average': round(Decimal(str(avg_percentage)), 2),
        'total_exams': total_exams,
        'failed_subjects_count': failed_count,
    }
