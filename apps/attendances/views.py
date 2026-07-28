import json
from apps.academics.models import Section
from apps.academics.models import SchoolClass
from apps.academics.models import AcademicYear
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from apps.core.decorators import role_required
from apps.teachers.models import Teacher
from apps.students.models import Student
from apps.parents.models import Parent

from .forms import AttendanceTakeForm, AttendanceHistoryFilterForm
from .models import AttendanceSession, AttendanceRecord
from .selectors import (
    get_active_class_teacher_assignment_for_teacher,
    get_attendance_sessions_for_assignment,
    get_student_attendance_summary,
)
from .services import (
    get_students_for_class_section,
    parse_attendance_data_from_post,
    create_daily_attendance_session,
    notify_parent_for_absent_student,
)


@login_required
@role_required('teacher')
def teacher_take_attendance(request):
    """
    Teacher marks daily attendance for selected class, section, and period.
    """
    teacher = Teacher.objects.filter(user=request.user).select_related('user').first()
    if not teacher:
        messages.error(request, "Teacher profile not found for your account.")
        return redirect('teacher_dashboard')

    # Load active academic year
    active_academic_year = (
        AcademicYear.objects.filter(is_current=True).first()
        or AcademicYear.objects.filter(status='active').first()
        or AcademicYear.objects.first()
    )

    # Get default class teacher assignment if available
    assignment = get_active_class_teacher_assignment_for_teacher(teacher)

    # Available classes
    classes = SchoolClass.objects.select_related('level').all().order_by('level__order', 'order', 'name')

    # Available periods
    period_choices = [
        ('first_period', 'Period 1 (First Period)'),
        ('period_2', 'Period 2'),
        ('period_3', 'Period 3'),
        ('period_4', 'Period 4'),
        ('period_5', 'Period 5'),
        ('period_6', 'Period 6'),
        ('period_7', 'Period 7'),
        ('period_8', 'Period 8'),
    ]

    # Pre-build sections grouped by class ID for client JS
    all_sections = Section.objects.select_related('school_class').all().order_by('name')
    sections_by_class = {}
    for sec in all_sections:
        sections_by_class.setdefault(sec.school_class_id, []).append({
            'id': sec.id,
            'name': sec.name,
        })
    sections_by_class_json = json.dumps(sections_by_class)

    # Read inputs from GET or POST
    if request.method == 'POST':
        date_str = request.POST.get('date', '').strip()
        class_id_str = request.POST.get('school_class', '').strip()
        section_id_str = request.POST.get('section', '').strip()
        period = request.POST.get('period', '').strip()
    else:
        date_str = request.GET.get('date', '').strip()
        class_id_str = request.GET.get('school_class', '').strip() or request.GET.get('class_id', '').strip()
        section_id_str = request.GET.get('section', '').strip() or request.GET.get('section_id', '').strip()
        period = request.GET.get('period', '').strip()

    # Parse selected date
    selected_date = timezone.localdate()
    if date_str:
        try:
            selected_date = timezone.datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            selected_date = timezone.localdate()

    date_formatted = selected_date.strftime('%Y-%m-%d')
    selected_day = selected_date.strftime('%A')

    # Pre-select class/section from teacher assignment if no class is selected
    if not class_id_str and assignment:
        class_id_str = str(assignment.school_class_id)
        if not section_id_str:
            section_id_str = str(assignment.section_id)

    if not period:
        period = 'first_period'

    selected_class_id = int(class_id_str) if class_id_str and class_id_str.isdigit() else None
    selected_section_id = int(section_id_str) if section_id_str and section_id_str.isdigit() else None

    # Load sections for selected class
    sections = Section.objects.filter(school_class_id=selected_class_id).order_by('name') if selected_class_id else Section.objects.none()

    students = []
    already_submitted = False
    existing_session = None

    if request.method == 'POST':
        has_validation_error = False

        if not date_str:
            messages.error(request, "Date missing. Please select a date.")
            has_validation_error = True
        if not selected_class_id:
            messages.error(request, "Class missing. Please select a class.")
            has_validation_error = True
        if not selected_section_id:
            messages.error(request, "Section missing. Please select a section.")
            has_validation_error = True
        if not period:
            messages.error(request, "Period missing. Please select a period.")
            has_validation_error = True

        if not has_validation_error:
            students_qs = Student.objects.filter(
                school_class_id=selected_class_id,
                section_id=selected_section_id,
                status='active'
            ).select_related('user', 'school_class', 'section', 'academic_year').order_by('roll_no', 'user__first_name', 'user__last_name')

            students = list(students_qs)
            if not students:
                messages.error(request, "No active students found for the selected class and section.")
                has_validation_error = True

        if not has_validation_error:
            # Check duplicate attendance using Academic Year + Date + Class + Section + Period
            duplicate_session = AttendanceSession.objects.filter(
                academic_year=active_academic_year,
                date=selected_date,
                school_class_id=selected_class_id,
                section_id=selected_section_id,
                taken_in_period=period
            ).first()

            if duplicate_session:
                messages.error(request, "Attendance has already been submitted for this class, section, period, and date.")
                already_submitted = True
                existing_session = duplicate_session
                has_validation_error = True

        if not has_validation_error:
            try:
                with transaction.atomic():
                    session = AttendanceSession.objects.create(
                        academic_year=active_academic_year,
                        school_class_id=selected_class_id,
                        section_id=selected_section_id,
                        date=selected_date,
                        marked_by=teacher,
                        taken_in_period=period,
                        remarks=request.POST.get('session_remarks', '').strip()
                    )

                    records = []
                    for st in students:
                        st_status = request.POST.get(f'status_{st.id}', AttendanceRecord.STATUS_ABSENT)
                        st_remark = request.POST.get(f'remark_{st.id}', '').strip()
                        if st_status not in [AttendanceRecord.STATUS_PRESENT, AttendanceRecord.STATUS_ABSENT, AttendanceRecord.STATUS_LATE, AttendanceRecord.STATUS_LEAVE]:
                            st_status = AttendanceRecord.STATUS_ABSENT

                        records.append(AttendanceRecord(
                            attendance_session=session,
                            student=st,
                            status=st_status,
                            remark=st_remark
                        ))

                    AttendanceRecord.objects.bulk_create(records)

                    # Trigger email notifications for absent students
                    created_records = AttendanceRecord.objects.filter(attendance_session=session).select_related('student', 'student__user')
                    absent_count_notified = 0
                    for rec in created_records:
                        if rec.status == AttendanceRecord.STATUS_ABSENT:
                            if notify_parent_for_absent_student(rec.student, rec):
                                absent_count_notified += 1

                msg = f"Attendance successfully submitted for Class {session.school_class.name} - Section {session.section.name} on {session.date}."
                if absent_count_notified > 0:
                    msg += f" Email absence alert(s) sent to parents of {absent_count_notified} absent student(s)."
                messages.success(request, msg)
                return redirect('teacher_attendance_history')

            except Exception as e:
                messages.error(request, f"Failed to submit attendance: {str(e)}")

    # GET request or fallback: load active students if class & section are selected
    if selected_class_id and selected_section_id and not students:
        students_qs = Student.objects.filter(
            school_class_id=selected_class_id,
            section_id=selected_section_id,
            status='active'
        ).select_related('user', 'school_class', 'section', 'academic_year').order_by('roll_no', 'user__first_name', 'user__last_name')

        students = list(students_qs)

        if active_academic_year:
            existing_session = AttendanceSession.objects.filter(
                academic_year=active_academic_year,
                date=selected_date,
                school_class_id=selected_class_id,
                section_id=selected_section_id,
                taken_in_period=period
            ).first()

            if existing_session:
                already_submitted = True
                messages.error(request, "Attendance has already been submitted for this class, section, period, and date.")

                records_map = {rec.student_id: rec for rec in existing_session.records.all()}
                for st in students:
                    rec = records_map.get(st.id)
                    if rec:
                        st.existing_status = rec.status
                        st.existing_remark = rec.remark or ''

    context = {
        'page_title': 'Take Attendance',
        'active_academic_year': active_academic_year,
        'teacher': teacher,
        'selected_date': selected_date,
        'date_formatted': date_formatted,
        'selected_day': selected_day,
        'classes': classes,
        'sections': sections,
        'sections_by_class_json': sections_by_class_json,
        'period_choices': period_choices,
        'selected_class_id': selected_class_id,
        'selected_section_id': selected_section_id,
        'selected_period': period,
        'students': students,
        'already_submitted': already_submitted,
        'existing_session': existing_session,
        'assignment': assignment,
    }
    return render(request, 'accounts/teacher_take_attendance.html', context)


@login_required
@role_required('teacher')
def teacher_attendance_history(request):
    teacher = get_object_or_404(Teacher, user=request.user)
    assignment = get_active_class_teacher_assignment_for_teacher(teacher)

    if assignment:
        sessions = get_attendance_sessions_for_assignment(assignment).select_related('academic_year', 'school_class', 'section', 'marked_by')
    else:
        sessions = AttendanceSession.objects.filter(marked_by=teacher).select_related('academic_year', 'school_class', 'section', 'marked_by').order_by('-date')

    filter_form = AttendanceHistoryFilterForm(request.GET or None)

    if filter_form.is_valid():
        date = filter_form.cleaned_data.get('date')
        month = filter_form.cleaned_data.get('month')
        year = filter_form.cleaned_data.get('year')

        if date:
            sessions = sessions.filter(date=date)
        if month:
            sessions = sessions.filter(date__month=month)
        if year:
            sessions = sessions.filter(date__year=year)

    context = {
        'page_title': 'Attendance History',
        'assignment': assignment,
        'sessions': sessions,
        'filter_form': filter_form,
    }
    return render(request, 'attendance/teacher_attendance_history.html', context)


@login_required
@role_required('admin')
def admin_attendance_list(request):
    sessions = (
        AttendanceSession.objects
        .select_related('academic_year', 'school_class', 'section', 'marked_by')
        .prefetch_related('records__student')
        .order_by('-date')
    )

    academic_year = request.GET.get('academic_year')
    school_class = request.GET.get('school_class')
    section = request.GET.get('section')
    date = request.GET.get('date')

    if academic_year:
        sessions = sessions.filter(academic_year_id=academic_year)
    if school_class:
        sessions = sessions.filter(school_class_id=school_class)
    if section:
        sessions = sessions.filter(section_id=section)
    if date:
        sessions = sessions.filter(date=date)

    context = {
        'page_title': 'Admin Attendance Records',
        'sessions': sessions,
    }
    return render(request, 'attendance/admin_attendance_list.html', context)


@login_required
@role_required('student')
def student_attendance_report(request):
    student = get_object_or_404(Student, user=request.user)

    records = (
        AttendanceRecord.objects
        .filter(student=student)
        .select_related('attendance_session', 'attendance_session__school_class', 'attendance_session__section')
        .order_by('-attendance_session__date')
    )

    summary = get_student_attendance_summary(student)
    total = summary.get('total', 0) or 0
    present = summary.get('present', 0) or 0
    attendance_percentage = round((present / total) * 100, 2) if total > 0 else 0

    context = {
        'page_title': 'My Attendance Report',
        'student': student,
        'records': records,
        'summary': summary,
        'attendance_percentage': attendance_percentage,
    }
    return render(request, 'attendance/student_attendance_report.html', context)


@login_required
@role_required('parent')
def parent_child_attendance_report(request):
    parent = get_object_or_404(Parent, user=request.user)

    children = getattr(parent, 'students', None)
    if children is None:
        children = Student.objects.filter(parent=parent)

    children = children.all() if hasattr(children, 'all') else children

    selected_child_id = request.GET.get('child')
    selected_child = None

    if selected_child_id:
        selected_child = get_object_or_404(Student, pk=selected_child_id)
        if hasattr(children, 'filter'):
            if not children.filter(pk=selected_child.pk).exists():
                messages.error(request, "You are not allowed to view this student.")
                return redirect('parent_dashboard')
        else:
            if selected_child not in children:
                messages.error(request, "You are not allowed to view this student.")
                return redirect('parent_dashboard')
    else:
        if hasattr(children, 'first'):
            selected_child = children.first()
        else:
            selected_child = children[0] if children else None

    records = []
    summary = {}
    attendance_percentage = 0

    if selected_child:
        records = (
            AttendanceRecord.objects
            .filter(student=selected_child)
            .select_related('attendance_session', 'attendance_session__school_class', 'attendance_session__section')
            .order_by('-attendance_session__date')
        )
        summary = get_student_attendance_summary(selected_child)
        total = summary.get('total', 0) or 0
        present = summary.get('present', 0) or 0
        attendance_percentage = round((present / total) * 100, 2) if total > 0 else 0

    context = {
        'page_title': 'Child Attendance Report',
        'parent': parent,
        'children': children,
        'selected_child': selected_child,
        'records': records,
        'summary': summary,
        'attendance_percentage': attendance_percentage,
    }
    return render(request, 'attendance/parent_child_attendance_report.html', context)