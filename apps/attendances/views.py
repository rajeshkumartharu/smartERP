import json
from datetime import timedelta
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
from .models import AttendanceSession, AttendanceRecord, StudentLeaveRequest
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
    """
    Admin Attendance Records overview list showing all historical attendance sessions.
    """
    sessions = (
        AttendanceSession.objects
        .select_related('academic_year', 'school_class', 'section', 'marked_by', 'marked_by__user')
        .prefetch_related('records')
        .order_by('-date', '-created_at')
    )

    academic_year = request.GET.get('academic_year', '').strip()
    school_class = request.GET.get('school_class', '').strip()
    section = request.GET.get('section', '').strip()
    date = request.GET.get('date', '').strip()

    if academic_year:
        sessions = sessions.filter(academic_year_id=academic_year)
    if school_class:
        sessions = sessions.filter(school_class_id=school_class)
    if section:
        sessions = sessions.filter(section_id=section)
    if date:
        sessions = sessions.filter(date=date)

    classes = SchoolClass.objects.all().order_by('name')
    sections = Section.objects.all().order_by('name')
    academic_years = AcademicYear.objects.all().order_by('-start_date')

    # Calculate statistics for each session
    session_list = []
    for s in sessions:
        recs = list(s.records.all())
        present = sum(1 for r in recs if r.status == 'present')
        absent = sum(1 for r in recs if r.status == 'absent')
        late = sum(1 for r in recs if r.status == 'late')
        leave = sum(1 for r in recs if r.status == 'leave')
        total = len(recs)
        pct = round((present / total) * 100, 1) if total > 0 else 0

        session_list.append({
            'session': s,
            'total': total,
            'present': present,
            'absent': absent,
            'late': late,
            'leave': leave,
            'pct': pct,
        })

    context = {
        'page_title': 'Attendance Records',
        'sessions_data': session_list,
        'classes': classes,
        'sections': sections,
        'academic_years': academic_years,
        'selected_year': academic_year,
        'selected_class': school_class,
        'selected_section': section,
        'selected_date': date,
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


@login_required
@role_required('admin')
def admin_leave_requests(request):
    """
    Admin management view for student leave requests.
    Supports approving/rejecting leave applications.
    When a leave is approved, attendance is automatically marked as LEAVE
    for each day in the requested date range.
    """
    if request.method == 'POST':
        leave_id = request.POST.get('leave_id')
        action = request.POST.get('action')  # 'approve' or 'reject'
        admin_remark = request.POST.get('admin_remark', '').strip()

        leave_req = get_object_or_404(StudentLeaveRequest, pk=leave_id)

        if action == 'approve':
            with transaction.atomic():
                leave_req.status = 'approved'
                leave_req.admin_remark = admin_remark
                leave_req.save()

                student = leave_req.student
                school_class = student.school_class
                section = student.section
                academic_year = student.academic_year or (
                    AcademicYear.objects.filter(is_current=True).first()
                    or AcademicYear.objects.filter(status='active').first()
                    or AcademicYear.objects.first()
                )

                marked_count = 0
                if school_class and section and academic_year:
                    current_date = leave_req.start_date
                    while current_date <= leave_req.end_date:
                        session, _ = AttendanceSession.objects.get_or_create(
                            academic_year=academic_year,
                            school_class=school_class,
                            section=section,
                            date=current_date,
                            defaults={
                                'taken_in_period': AttendanceSession.PERIOD_FIRST,
                                'remarks': f"Auto-generated for approved leave #{leave_req.id}"
                            }
                        )

                        rec, _ = AttendanceRecord.objects.get_or_create(
                            attendance_session=session,
                            student=student,
                            defaults={
                                'status': AttendanceRecord.STATUS_LEAVE,
                                'remark': f"Approved Leave: {leave_req.get_leave_type_display()}"
                            }
                        )
                        rec.status = AttendanceRecord.STATUS_LEAVE
                        if not rec.remark:
                            rec.remark = f"Approved Leave: {leave_req.get_leave_type_display()}"
                        rec.save()

                        marked_count += 1
                        current_date += timedelta(days=1)

            messages.success(
                request,
                f"Leave request for {student.user.get_full_name()} approved! "
                f"Attendance marked as LEAVE for {marked_count} day(s)."
            )

        elif action == 'reject':
            leave_req.status = 'rejected'
            leave_req.admin_remark = admin_remark
            leave_req.save()
            messages.info(request, f"Leave request for {leave_req.student.user.get_full_name()} rejected.")

        return redirect('admin_leave_requests')

    leave_requests = StudentLeaveRequest.objects.select_related(
        'student', 'student__user', 'student__school_class', 'student__section'
    ).order_by('-applied_on')

    status_filter = request.GET.get('status', '').strip()
    search_query = request.GET.get('q', '').strip()

    if status_filter in ['pending', 'approved', 'rejected']:
        leave_requests = leave_requests.filter(status=status_filter)

    if search_query:
        leave_requests = leave_requests.filter(
            Q(student__user__first_name__icontains=search_query) |
            Q(student__user__last_name__icontains=search_query) |
            Q(student__student_id__icontains=search_query) |
            Q(reason__icontains=search_query)
        )

    all_reqs = StudentLeaveRequest.objects.all()
    total_count = all_reqs.count()
    pending_count = all_reqs.filter(status='pending').count()
    approved_count = all_reqs.filter(status='approved').count()
    rejected_count = all_reqs.filter(status='rejected').count()

    context = {
        'page_title': 'Student Leave Requests',
        'leave_requests': leave_requests,
        'status_filter': status_filter,
        'search_query': search_query,
        'total_count': total_count,
        'pending_count': pending_count,
        'approved_count': approved_count,
        'rejected_count': rejected_count,
    }
    return render(request, 'attendance/admin_leave_requests.html', context)


@login_required
@role_required('admin')
def admin_daily_attendance_report(request):
    """
    Comprehensive Daily Attendance Report view for Administrators.
    Shows overall metrics, class-wise breakdown, and individual student attendance roster for any selected date.
    """
    selected_date_str = request.GET.get('date', '').strip()
    selected_class_id = request.GET.get('school_class', '').strip()
    selected_section_id = request.GET.get('section', '').strip()
    selected_status = request.GET.get('status', '').strip()
    search_query = request.GET.get('q', '').strip()

    # Parse date
    if selected_date_str:
        try:
            selected_date = timezone.datetime.strptime(selected_date_str, '%Y-%m-%d').date()
        except ValueError:
            selected_date = timezone.now().date()
    else:
        selected_date = timezone.now().date()

    classes = SchoolClass.objects.all().order_by('name')
    sections = Section.objects.all().order_by('name')

    # Total active students count
    active_students_qs = Student.objects.filter(status='active')
    if selected_class_id:
        active_students_qs = active_students_qs.filter(school_class_id=selected_class_id)
    if selected_section_id:
        active_students_qs = active_students_qs.filter(section_id=selected_section_id)
    
    total_enrolled = active_students_qs.count()

    # Query attendance records for the selected date
    records_qs = AttendanceRecord.objects.filter(
        attendance_session__date=selected_date
    ).select_related(
        'student', 'student__user', 'student__school_class', 'student__section',
        'attendance_session', 'attendance_session__marked_by', 'attendance_session__marked_by__user'
    )

    if selected_class_id:
        records_qs = records_qs.filter(student__school_class_id=selected_class_id)
    if selected_section_id:
        records_qs = records_qs.filter(student__section_id=selected_section_id)
    if selected_status:
        records_qs = records_qs.filter(status=selected_status)
    if search_query:
        records_qs = records_qs.filter(
            Q(student__user__first_name__icontains=search_query) |
            Q(student__user__last_name__icontains=search_query) |
            Q(student__roll_no__icontains=search_query) |
            Q(student__student_id__icontains=search_query)
        )

    records = list(records_qs.order_by('student__school_class__name', 'student__section__name', 'student__roll_no'))

    # Aggregate overall stats for selected date
    all_date_records = AttendanceRecord.objects.filter(attendance_session__date=selected_date)
    if selected_class_id:
        all_date_records = all_date_records.filter(student__school_class_id=selected_class_id)
    if selected_section_id:
        all_date_records = all_date_records.filter(student__section_id=selected_section_id)

    present_count = all_date_records.filter(status='present').count()
    absent_count = all_date_records.filter(status='absent').count()
    late_count = all_date_records.filter(status='late').count()
    leave_count = all_date_records.filter(status='leave').count()
    total_marked = present_count + absent_count + late_count + leave_count

    present_pct = round((present_count / total_enrolled) * 100, 1) if total_enrolled > 0 else 0
    absent_pct = round((absent_count / total_enrolled) * 100, 1) if total_enrolled > 0 else 0
    late_pct = round((late_count / total_enrolled) * 100, 1) if total_enrolled > 0 else 0
    leave_pct = round((leave_count / total_enrolled) * 100, 1) if total_enrolled > 0 else 0

    # Class-wise attendance matrix summary
    class_summary = []
    for cls in classes:
        cls_students = Student.objects.filter(school_class=cls, status='active')
        cls_enrolled = cls_students.count()
        if cls_enrolled == 0:
            continue
        
        cls_recs = AttendanceRecord.objects.filter(
            attendance_session__date=selected_date,
            student__school_class=cls
        )
        c_present = cls_recs.filter(status='present').count()
        c_absent = cls_recs.filter(status='absent').count()
        c_late = cls_recs.filter(status='late').count()
        c_leave = cls_recs.filter(status='leave').count()
        c_marked = c_present + c_absent + c_late + c_leave

        c_session = AttendanceSession.objects.filter(
            date=selected_date,
            school_class=cls
        ).select_related('marked_by', 'marked_by__user').first()

        class_summary.append({
            'school_class': cls,
            'enrolled': cls_enrolled,
            'present': c_present,
            'absent': c_absent,
            'late': c_late,
            'leave': c_leave,
            'marked': c_marked,
            'present_pct': round((c_present / cls_enrolled) * 100, 1) if cls_enrolled > 0 else 0,
            'session': c_session,
            'is_submitted': c_marked > 0,
        })

    context = {
        'page_title': 'Daily Attendance Report',
        'selected_date': selected_date.strftime('%Y-%m-%d'),
        'selected_date_obj': selected_date,
        'classes': classes,
        'sections': sections,
        'selected_class_id': selected_class_id,
        'selected_section_id': selected_section_id,
        'selected_status': selected_status,
        'search_query': search_query,

        'total_enrolled': total_enrolled,
        'total_marked': total_marked,
        'present_count': present_count,
        'absent_count': absent_count,
        'late_count': late_count,
        'leave_count': leave_count,
        'late_leave_count': late_count + leave_count,

        'present_pct': present_pct,
        'absent_pct': absent_pct,
        'late_pct': late_pct,
        'leave_pct': leave_pct,

        'class_summary': class_summary,
        'records': records,
    }
    return render(request, 'attendance/admin_daily_attendance_report.html', context)


@login_required
@role_required('admin')
def low_attendance_alerts(request):
    """
    Admin view for identifying students with low attendance (< 75% threshold)
    and issuing warning notifications.
    """
    threshold_str = request.GET.get('threshold', '75').strip()
    selected_class_id = request.GET.get('school_class', '').strip()
    selected_section_id = request.GET.get('section', '').strip()
    search_query = request.GET.get('q', '').strip()

    try:
        threshold = float(threshold_str)
    except ValueError:
        threshold = 75.0

    classes = SchoolClass.objects.all().order_by('name')
    sections = Section.objects.all().order_by('name')

    students_qs = Student.objects.filter(status='active').select_related(
        'user', 'school_class', 'section'
    ).prefetch_related('parents', 'parents__user')

    if selected_class_id:
        students_qs = students_qs.filter(school_class_id=selected_class_id)
    if selected_section_id:
        students_qs = students_qs.filter(section_id=selected_section_id)
    if search_query:
        students_qs = students_qs.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(roll_no__icontains=search_query) |
            Q(student_id__icontains=search_query)
        )

    at_risk_students = []
    critical_count = 0
    warning_count = 0

    for st in students_qs:
        summary = get_student_attendance_summary(st)
        total = summary.get('total', 0) or 0
        present = summary.get('present', 0) or 0
        absent = summary.get('absent', 0) or 0
        late = summary.get('late', 0) or 0
        leave = summary.get('leave', 0) or 0

        pct = round((present / total) * 100, 1) if total > 0 else 100.0

        if pct < threshold and total > 0:
            risk_level = 'critical' if pct < 65.0 else 'warning'
            if risk_level == 'critical':
                critical_count += 1
            else:
                warning_count += 1

            parent = st.parents.first()

            at_risk_students.append({
                'student': st,
                'parent': parent,
                'total': total,
                'present': present,
                'absent': absent,
                'late': late,
                'leave': leave,
                'pct': pct,
                'risk_level': risk_level,
            })

    # Sort by attendance percentage ascending (worst first)
    at_risk_students.sort(key=lambda x: x['pct'])

    context = {
        'page_title': 'Low Attendance Risk Alerts',
        'at_risk_students': at_risk_students,
        'threshold': threshold,
        'classes': classes,
        'sections': sections,
        'selected_class_id': selected_class_id,
        'selected_section_id': selected_section_id,
        'search_query': search_query,
        'total_at_risk': len(at_risk_students),
        'critical_count': critical_count,
        'warning_count': warning_count,
    }
    return render(request, 'attendance/low_attendance_alerts.html', context)