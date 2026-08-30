from decimal import Decimal
from typing import Dict, Any, List
from .gemini_service import generate_student_performance_insights


def compute_student_status(
    *,
    academic_metrics: Dict[str, Any],
    attendance_metrics: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Pure deterministic rule engine that processes normalized academic & attendance metrics
    and calculates:
      - performance_score (0.00 - 100.00)
      - risk_score (0.00 - 100.00)
      - status ('excellent', 'good', 'average', 'at_risk')
      - risk_indicators (List[str])
    """
    gpa = Decimal(str(academic_metrics.get('overall_gpa', 0.0)))
    acad_avg = Decimal(str(academic_metrics.get('academic_average', 0.0)))
    failed_count = int(academic_metrics.get('failed_subjects_count', 0))
    total_exams = int(academic_metrics.get('total_exams', 0))
    att_pct = Decimal(str(attendance_metrics.get('attendance_percentage', 100.0)))

    # 1. Performance Score Calculation (60% Academics + 40% Attendance)
    perf_score = (acad_avg * Decimal("0.60")) + (att_pct * Decimal("0.40"))
    perf_score = min(Decimal("100.00"), max(Decimal("0.00"), perf_score))

    # 2. Risk Score & Risk Indicator Identification
    risk_score = Decimal("0.00")
    risk_indicators: List[str] = []

    # Attendance Risk Flags
    if att_pct < Decimal("75.00"):
        risk_score += Decimal("35.00")
        risk_indicators.append(f"Low Attendance ({att_pct:.1f}%)")
    if att_pct < Decimal("60.00"):
        risk_score += Decimal("25.00")

    # GPA Risk Flags
    if gpa < Decimal("2.00") and total_exams > 0:
        risk_score += Decimal("30.00")
        risk_indicators.append(f"Low GPA ({gpa:.2f})")
    if gpa < Decimal("1.60") and total_exams > 0:
        risk_score += Decimal("15.00")

    # Failing Subject Risk Flags
    if failed_count > 0:
        penalty = Decimal(str(failed_count * 20))
        risk_score += penalty
        risk_indicators.append(f"Failed in {failed_count} Subject(s)")

    risk_score = min(Decimal("100.00"), risk_score)

    # 3. Status Classification Rules
    if risk_score >= Decimal("40.00") or att_pct < Decimal("75.00") or failed_count > 0 or (gpa < Decimal("2.00") and total_exams > 0):
        status = 'at_risk'
    elif att_pct >= Decimal("90.00") and gpa >= Decimal("3.60") and failed_count == 0:
        status = 'excellent'
    elif att_pct >= Decimal("80.00") and gpa >= Decimal("2.80") and failed_count == 0:
        status = 'good'
    else:
        status = 'average'

    return {
        'performance_score': round(perf_score, 2),
        'risk_score': round(risk_score, 2),
        'status': status,
        'risk_indicators': risk_indicators,
    }


def compute_student_status_with_ai(
    *,
    student_name: str,
    class_name: str,
    academic_metrics: Dict[str, Any],
    attendance_metrics: Dict[str, Any],
    include_ai: bool = True
) -> Dict[str, Any]:
    """
    Evaluates student performance using the deterministic status engine, and optionally enriches
    the result with personalized Gemini AI insights and actionable recommendations.
    """
    evaluation = compute_student_status(
        academic_metrics=academic_metrics,
        attendance_metrics=attendance_metrics
    )

    if include_ai:
        ai_insights = generate_student_performance_insights(
            student_name=student_name,
            class_name=class_name,
            overall_gpa=float(academic_metrics.get('overall_gpa', 0.0)),
            academic_average=float(academic_metrics.get('academic_average', 0.0)),
            attendance_percentage=float(attendance_metrics.get('attendance_percentage', 100.0)),
            status=evaluation['status'],
            risk_indicators=evaluation['risk_indicators'],
            failed_subjects_count=int(academic_metrics.get('failed_subjects_count', 0))
        )
        evaluation.update(ai_insights)
    else:
        evaluation.update({
            "ai_summary": "",
            "teacher_recommendations": "",
            "parent_recommendations": "",
            "is_ai_generated": False
        })

    return evaluation
