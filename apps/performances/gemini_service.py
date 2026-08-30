import os
import logging
from decouple import config
import google.generativeai as genai

logger = logging.getLogger(__name__)

# Fetch Gemini API Key from environment or .env
GEMINI_API_KEY = config('GEMINI_API_KEY', default=os.getenv('GEMINI_API_KEY', ''))

if GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
    except Exception as e:
        logger.warning(f"Failed to configure Google Generative AI: {e}")


def generate_student_performance_insights(
    *,
    student_name: str,
    class_name: str,
    overall_gpa: float,
    academic_average: float,
    attendance_percentage: float,
    status: str,
    risk_indicators: list,
    failed_subjects_count: int = 0
) -> dict:
    """
    Calls Google Gemini API to generate personalized AI performance insights
    and actionable recommendations for a student based on real-time ERP evaluation data.
    
    Returns a dictionary with:
      - 'ai_summary': Brief qualitative feedback
      - 'teacher_recommendations': Action items for teachers
      - 'parent_recommendations': Guidance for parents
      - 'is_ai_generated': Boolean flag indicating if AI call succeeded
    """
    if not GEMINI_API_KEY:
        return _generate_fallback_insights(
            student_name=student_name,
            status=status,
            risk_indicators=risk_indicators,
            failed_subjects_count=failed_subjects_count
        )

    prompt = f"""
You are an expert AI Educational Counselor and Academic Performance Advisor for SmartSchool ERP.

Analyze the following real-time student evaluation data and provide structured feedback:

Student Name: {student_name}
Class: {class_name}
Overall GPA: {overall_gpa:.2f} / 4.00
Academic Average: {academic_average:.1f}%
Attendance Rate: {attendance_percentage:.1f}%
Evaluation Status: {status.upper()}
Failed Subjects Count: {failed_subjects_count}
Identified Risk Flags: {", ".join(risk_indicators) if risk_indicators else "None"}

Generate a concise evaluation response formatted EXACTLY into three bulleted sections:
1. SUMMARY: A 2-3 sentence overview of the student's current status and key observations.
2. TEACHER ACTION ITEMS: 2 specific, realistic classroom/remedial recommendations for teachers.
3. PARENT ACTION ITEMS: 2 supportive home recommendations for parents.

Keep the tone encouraging, professional, and actionable. Do not use markdown headers (# or ##), just bold standard labels.
"""

    try:
        # Use supported model gemini-3.6-flash
        model = genai.GenerativeModel("gemini-3.6-flash")
        response = model.generate_content(prompt)


        text = response.text.strip() if response and response.text else ""

        if text:
            # Parse sections if available
            summary = ""
            teacher_rec = ""
            parent_rec = ""

            parts = text.split("\n\n")
            for part in parts:
                if "SUMMARY:" in part.upper():
                    summary = part.replace("SUMMARY:", "").strip()
                elif "TEACHER ACTION ITEMS:" in part.upper():
                    teacher_rec = part.replace("TEACHER ACTION ITEMS:", "").strip()
                elif "PARENT ACTION ITEMS:" in part.upper():
                    parent_rec = part.replace("PARENT ACTION ITEMS:", "").strip()

            if not summary:
                summary = text

            return {
                "ai_summary": summary,
                "teacher_recommendations": teacher_rec or "Focus on concepts where marks were low and ensure regular attendance.",
                "parent_recommendations": parent_rec or "Maintain a consistent study schedule at home and monitor daily attendance.",
                "is_ai_generated": True
            }

    except Exception as e:
        logger.error(f"Gemini API error during student evaluation generation: {e}")

    # Fallback if API fails or quota exceeded
    return _generate_fallback_insights(
        student_name=student_name,
        status=status,
        risk_indicators=risk_indicators,
        failed_subjects_count=failed_subjects_count
    )


def _generate_fallback_insights(
    *,
    student_name: str,
    status: str,
    risk_indicators: list,
    failed_subjects_count: int
) -> dict:
    """
    Deterministic rule-based fallback response generator when Gemini API is offline or unconfigured.
    """
    if status == 'at_risk':
        reasons = ", ".join(risk_indicators) if risk_indicators else "academic and attendance flags"
        summary = f"{student_name} is currently evaluated as AT RISK due to {reasons}. Immediate counseling and academic support are recommended."
        teacher_rec = f"Provide targeted remedial assistance in core subjects ({failed_subjects_count} failed) and check daily attendance."
        parent_rec = "Coordinate with class teacher to address attendance gaps and establish a structured evening study routine."
    elif status == 'excellent':
        summary = f"{student_name} demonstrates outstanding performance with excellent academic marks and regular class participation."
        teacher_rec = "Encourage participation in advanced academic competitions and peer-mentoring programs."
        parent_rec = "Acknowledge and praise academic achievements while maintaining motivation and healthy balance."
    elif status == 'good':
        summary = f"{student_name} shows strong performance with good attendance and steady academic progress."
        teacher_rec = "Identify specific subjects where score can be improved from good to outstanding."
        parent_rec = "Support ongoing study habits and encourage consistent revision before terminal exams."
    else:  # average
        summary = f"{student_name} exhibits satisfactory academic performance and attendance, with scope for improvement."
        teacher_rec = "Provide regular feedback on class tests and encourage active classroom participation."
        parent_rec = "Review daily homework completion and encourage dedicated preparation for upcoming exams."

    return {
        "ai_summary": summary,
        "teacher_recommendations": teacher_rec,
        "parent_recommendations": parent_rec,
        "is_ai_generated": False
    }
