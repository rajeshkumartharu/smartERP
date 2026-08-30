from decimal import Decimal

from .models import GradeScale


MAX_GPA = Decimal("4.00")


def calculate_grade_and_gpa(percentage):
    """
    Calculate grade and GPA from the GradeScale table.

    GPA can never exceed 4.00.
    """

    percentage = Decimal(str(percentage))

    grade_scale = (
        GradeScale.objects
        .filter(
            min_percentage__lte=percentage,
            max_percentage__gte=percentage,
        )
        .order_by("-min_percentage")
        .first()
    )

    if grade_scale:
        gpa = min(
            grade_scale.grade_point,
            MAX_GPA
        )
        return {
            "grade": grade_scale.name,
            "gpa": gpa,
            "remarks": grade_scale.remarks or "",
        }

    # Standard grading scale fallback when GradeScale table is empty or missing range
    if percentage >= 90:
        return {"grade": "A+", "gpa": Decimal("4.00"), "remarks": "Outstanding"}
    elif percentage >= 80:
        return {"grade": "A", "gpa": Decimal("3.60"), "remarks": "Excellent"}
    elif percentage >= 70:
        return {"grade": "B+", "gpa": Decimal("3.20"), "remarks": "Very Good"}
    elif percentage >= 60:
        return {"grade": "B", "gpa": Decimal("2.80"), "remarks": "Good"}
    elif percentage >= 50:
        return {"grade": "C+", "gpa": Decimal("2.40"), "remarks": "Satisfactory"}
    elif percentage >= 40:
        return {"grade": "C", "gpa": Decimal("2.00"), "remarks": "Acceptable"}
    elif percentage >= 35:
        return {"grade": "D", "gpa": Decimal("1.60"), "remarks": "Basic"}
    else:
        return {"grade": "F", "gpa": Decimal("0.00"), "remarks": "Not Graded"}