from django.db import transaction
from django.core.exceptions import PermissionDenied, ValidationError

from .models import (
    ClassTeacherAssignment,
    AttendanceSession,
    AttendanceRecord,
)

# Adjust import path to your project
from apps.students.models import Student


def get_active_class_teacher_assignment(teacher):
    return (
        ClassTeacherAssignment.objects
        .select_related('academic_year', 'school_class', 'section')
        .filter(teacher=teacher, is_active=True)
        .first()
    )


def get_students_for_class_section(school_class, section):
    """
    Adjust field names if your Student model uses another structure.
    """
    return (
        Student.objects
        .filter(
            school_class=school_class,
            section=section,
            status='active'
        )
        .select_related('user', 'school_class', 'section')
        .order_by('roll_no', 'user__first_name')
    )


def attendance_session_exists(academic_year, school_class, section, date):
    return AttendanceSession.objects.filter(
        academic_year=academic_year,
        school_class=school_class,
        section=section,
        date=date
    ).exists()


def parse_attendance_data_from_post(request_post, students):
    """
    Reads:
      status_<student_id>
      remark_<student_id>
    from POST and returns a normalized list.
    """
    attendance_data = []

    for student in students:
        status = request_post.get(f'status_{student.pk}', AttendanceRecord.STATUS_PRESENT)
        remark = request_post.get(f'remark_{student.pk}', '').strip()

        if status not in {
            AttendanceRecord.STATUS_PRESENT,
            AttendanceRecord.STATUS_ABSENT,
            AttendanceRecord.STATUS_LATE,
            AttendanceRecord.STATUS_LEAVE
        }:
            raise ValidationError(f"Invalid attendance status for student {student}.")

        attendance_data.append({
            'student': student,
            'status': status,
            'remark': remark,
        })

    return attendance_data


from django.core.mail import send_mail
from django.conf import settings


def notify_parent_for_absent_student(student, attendance_record):
    """
    Sends email notification to the absent student's parent(s).
    """
    recipients = []

    # 1. Fetch from student.parents ManyToMany relation
    if hasattr(student, 'parents'):
        for parent in student.parents.select_related('user').all():
            if parent.user and parent.user.email:
                recipients.append(parent.user.email)

    # 2. Fallback to student.parent ForeignKey relation if present
    if not recipients and hasattr(student, 'parent') and student.parent:
        if student.parent.user and student.parent.user.email:
            recipients.append(student.parent.user.email)

    # 3. Fallback to student's own user email
    if not recipients and hasattr(student, 'user') and student.user and student.user.email:
        recipients.append(student.user.email)

    recipients = list(set(recipients))
    if not recipients:
        return False

    session = getattr(attendance_record, 'attendance_session', None)
    student_name = student.user.get_full_name() or student.user.username
    class_name = session.school_class.name if session and session.school_class else (student.school_class.name if student.school_class else 'N/A')
    section_name = session.section.name if session and session.section else (student.section.name if student.section else 'N/A')
    date_str = str(session.date) if session else 'Today'

    subject = f"Absence Alert: {student_name} was marked ABSENT on {date_str}"
    
    message = (
        f"Dear Parent / Guardian,\n\n"
        f"This is an automated attendance notification from SmartSchool ERP.\n\n"
        f"• Student Name : {student_name}\n"
        f"• Roll Number  : {student.roll_no or 'N/A'}\n"
        f"• Class & Sec  : Class {class_name} - Section {section_name}\n"
        f"• Date         : {date_str}\n"
        f"• Status       : ABSENT\n"
    )
    if attendance_record.remark:
        message += f"• Remarks      : {attendance_record.remark}\n"

    message += (
        f"\nIf you have any questions or believe this is an error, please contact the class teacher or school administration.\n\n"
        f"Warm regards,\n"
        f"SmartSchool Administration"
    )

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@smartschool.edu'),
            recipient_list=recipients,
            fail_silently=True,
        )
        attendance_record.notified_parent = True
        attendance_record.save(update_fields=['notified_parent'])
        return True
    except Exception:
        return False


@transaction.atomic
def create_daily_attendance_session(*, teacher, assignment, date, remarks, attendance_data):
    """
    Creates AttendanceSession + AttendanceRecord rows in one transaction.
    """
    if not assignment:
        raise PermissionDenied("No active class teacher assignment found.")

    if assignment.teacher != teacher:
        raise PermissionDenied("You are not allowed to mark attendance for this class.")

    if attendance_session_exists(
        assignment.academic_year,
        assignment.school_class,
        assignment.section,
        date
    ):
        raise ValidationError("Attendance for this class has already been marked for this date.")

    session = AttendanceSession.objects.create(
        academic_year=assignment.academic_year,
        school_class=assignment.school_class,
        section=assignment.section,
        date=date,
        marked_by=teacher,
        taken_in_period=AttendanceSession.PERIOD_FIRST,
        remarks=remarks or ''
    )

    records = []
    for row in attendance_data:
        student = row['student']

        # Validate student belongs to same class-section
        if student.school_class != assignment.school_class or student.section != assignment.section:
            raise ValidationError(
                f"Student {student} does not belong to {assignment.school_class} {assignment.section}."
            )

        records.append(
            AttendanceRecord(
                attendance_session=session,
                student=student,
                status=row['status'],
                remark=row['remark']
            )
        )

    AttendanceRecord.objects.bulk_create(records)

    # Re-fetch for absent notifications if needed
    created_records = AttendanceRecord.objects.filter(attendance_session=session).select_related('student')

    for record in created_records:
        if record.status == AttendanceRecord.STATUS_ABSENT:
            notify_parent_for_absent_student(record.student, record)

    return session