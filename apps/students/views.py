from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.views.decorators.http import (require_GET, require_http_methods,)
import openpyxl
from django.shortcuts import get_object_or_404
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from django.db import transaction
from apps.core.decorators import role_required
from apps.core.services import (
    process_student_excel_import,
)
from apps.students.models import Student
from django.db.models import Q
from apps.accounts.models import User

from apps.students.studentforms import StudentExcelImportForm

from apps.core.decorators import role_required
from apps.students.forms import StudentBulkImportForm
from apps.core.services import process_student_excel_import
from apps.core.utils.import_helpers import (
    generate_student_import_template,
    generate_failed_rows_excel
)


from decimal import Decimal
from django.contrib.auth.decorators import login_required
from apps.attendances.selectors import get_student_attendance_summary
from apps.attendances.models import AttendanceRecord, StudentLeaveRequest
from django.db.models import Count, Q

from datetime import date, datetime
from apps.performances.academic_service import fetch_student_academic_metrics
from apps.academics.models import (
    MarkEntry, StudentEvaluation, Exam, ClassTimetable,
    Subject, SubjectClassMapping, TeacherSubjectAssignment, ExamSchedule
)
from apps.core.models import Announcement


@role_required('student')
def student_dashboard(request):
    try:
        profile = request.user.student_profile
    except ObjectDoesNotExist:
        profile = None

    attendance_summary = None
    today_status = None
    recent_records = []
    academic_metrics = None
    recent_marks = []
    student_evaluation = None

    if profile:
        summary = get_student_attendance_summary(profile)
        total = summary['total'] or 0
        present = summary['present'] or 0
        absent = summary['absent'] or 0
        late = summary['late'] or 0
        leave = summary['leave'] or 0

        pct = round((present / total * 100), 1) if total > 0 else 0

        attendance_summary = {
            'total_days': total,
            'present_days': present,
            'absent_days': absent,
            'late_days': late,
            'leave_days': leave,
            'percentage': pct,
        }

        today_record = AttendanceRecord.objects.filter(
            student=profile,
            attendance_session__date=date.today()
        ).select_related('attendance_session').first()

        if today_record:
            today_status = today_record.status

        recent_records = AttendanceRecord.objects.filter(
            student=profile
        ).select_related(
            'attendance_session',
            'attendance_session__school_class',
            'attendance_session__section'
        ).order_by('-attendance_session__date')[:5]

        if profile.academic_year:
            academic_metrics = fetch_student_academic_metrics(profile, profile.academic_year)
            student_evaluation = StudentEvaluation.objects.filter(
                student=profile,
                academic_year=profile.academic_year
            ).first()

        recent_marks = MarkEntry.objects.filter(
            student=profile
        ).select_related(
            'subject',
            'exam',
            'academic_year'
        ).order_by('-id')[:5]

    announcement_qs = Announcement.objects.filter(target_audience__in=['all', 'students'])
    if profile and profile.school_class:
        announcement_qs = announcement_qs.filter(Q(school_class=profile.school_class) | Q(school_class__isnull=True))
    announcements = announcement_qs.select_related('posted_by').order_by('-is_pinned', '-created_at')[:5]

    context = {
        'page_title': 'Student Dashboard',
        'profile': profile,
        'attendance_summary': attendance_summary,
        'today_status': today_status,
        'recent_records': recent_records,
        'academic_metrics': academic_metrics,
        'recent_marks': recent_marks,
        'student_evaluation': student_evaluation,
        'announcements': announcements,
    }
    return render(request, 'dashboard/student_dashboard.html', context)


@login_required
@role_required('student', 'parent')
def student_announcements(request):
    is_parent = getattr(request.user, 'role', '') == 'parent' or hasattr(request.user, 'parent_profile')

    if is_parent:
        announcement_qs = Announcement.objects.filter(target_audience__in=['all', 'parents', 'students'])
        profile = getattr(request.user, 'parent_profile', None)
        base_template = 'base/parent_base.html'
    else:
        try:
            profile = request.user.student_profile
        except ObjectDoesNotExist:
            profile = None

        announcement_qs = Announcement.objects.filter(target_audience__in=['all', 'students'])
        if profile and profile.school_class:
            announcement_qs = announcement_qs.filter(Q(school_class=profile.school_class) | Q(school_class__isnull=True))
        base_template = 'base/student_base.html'

    announcements_list = announcement_qs.select_related('posted_by').order_by('-is_pinned', '-created_at')

    context = {
        'page_title': 'Notices & Announcements',
        'profile': profile,
        'is_parent': is_parent,
        'base_template': base_template,
        'announcements': announcements_list,
    }
    return render(request, 'students/student_announcements.html', context)



@login_required
@role_required('student')
def student_profile(request):
    try:
        profile = request.user.student_profile
    except ObjectDoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('student_dashboard')

    if request.method == 'POST':
        contact_no = request.POST.get('contact_no', '').strip()
        address = request.POST.get('address', '').strip()
        gender = request.POST.get('gender', '').strip()

        if 'profile_image' in request.FILES:
            profile.profile_image = request.FILES['profile_image']

        profile.contact_no = contact_no
        profile.address = address
        if gender in ['male', 'female', 'other']:
            profile.gender = gender

        profile.save()
        messages.success(request, "Your profile details have been updated successfully!")
        return redirect('student_profile')

    parents = profile.parents.select_related('user').all()

    context = {
        'page_title': 'My Profile',
        'student': profile,
        'parents': parents,
    }
    return render(request, 'students/student_profile.html', context)




@login_required
@role_required('student', 'parent')
def student_results(request):
    """
    Renders published examination results and academic report cards for student or parent's child.
    """
    is_parent = False
    children = []

    if getattr(request.user, 'role', '') == 'parent' or hasattr(request.user, 'parent_profile'):
        is_parent = True
        try:
            profile = request.user.parent_profile
            children = profile.students.select_related('user', 'school_class', 'section', 'academic_year').all()
        except ObjectDoesNotExist:
            children = []

        if not children.exists():
            messages.error(request, "No linked student profile found for your parent account.")
            return redirect('parent_dashboard')

        child_id = request.GET.get('child_id') or request.GET.get('student_id')
        student = None
        if child_id and child_id.isdigit():
            student = children.filter(id=child_id).first()
        if not student:
            student = children.first()
    else:
        try:
            student = request.user.student_profile
        except ObjectDoesNotExist:
            messages.error(request, "Student profile not found.")
            return redirect('student_dashboard')

    # Fetch published marks strictly (unpublished/draft/submitted marks are hidden until Admin publishes them)
    published_marks = MarkEntry.objects.filter(
        student=student,
        status='published'
    ).select_related(
        'subject',
        'exam',
        'academic_year',
        'school_class',
        'section'
    ).order_by('exam__id', 'subject__name')

    # Available Exams list for filter (only exams with published results)
    exams_list = Exam.objects.filter(
        mark_entries__student=student,
        mark_entries__status='published'
    ).distinct()

    selected_exam_id = request.GET.get('exam_id', '').strip()
    selected_exam = None
    if selected_exam_id:
        try:
            selected_exam = exams_list.get(id=selected_exam_id)
            published_marks = published_marks.filter(exam=selected_exam)
        except (ValueError, ObjectDoesNotExist):
            selected_exam = None

    # Group marks by Exam
    exam_groups = {}
    for mark in published_marks:
        exam_obj = mark.exam
        if exam_obj not in exam_groups:
            exam_groups[exam_obj] = {
                'exam': exam_obj,
                'marks': [],
                'total_obtained': Decimal('0.00'),
                'total_max': Decimal('0.00'),
                'gpa_sum': Decimal('0.00'),
                'subject_count': 0,
                'has_failed': False,
            }
        exam_groups[exam_obj]['marks'].append(mark)
        exam_groups[exam_obj]['total_obtained'] += (mark.total_marks or Decimal('0.00'))
        exam_groups[exam_obj]['total_max'] += Decimal('100.00')
        if mark.gpa:
            exam_groups[exam_obj]['gpa_sum'] += mark.gpa
        exam_groups[exam_obj]['subject_count'] += 1
        if (mark.percentage and mark.percentage < Decimal('35.00')) or mark.grade == 'F':
            exam_groups[exam_obj]['has_failed'] = True

    reports = []
    for exam_obj, data in exam_groups.items():
        count = data['subject_count']
        obtained = data['total_obtained']
        max_marks = data['total_max']
        avg_pct = round((obtained / max_marks * Decimal('100.00')), 2) if max_marks > 0 else Decimal('0.00')
        avg_gpa = round((data['gpa_sum'] / Decimal(str(count))), 2) if count > 0 else Decimal('0.00')

        status = 'FAIL' if data['has_failed'] else ('PASS' if avg_pct >= Decimal('35.00') else 'FAIL')

        reports.append({
            'exam': exam_obj,
            'marks': data['marks'],
            'total_obtained': obtained,
            'total_max': max_marks,
            'avg_percentage': avg_pct,
            'avg_gpa': avg_gpa,
            'status': status,
            'subject_count': count,
        })

    overall_metrics = fetch_student_academic_metrics(student, student.academic_year) if student.academic_year else None
    base_template = 'base/parent_base.html' if is_parent else 'base/student_base.html'

    context = {
        'base_template': base_template,
        'is_parent': is_parent,
        'children': children,
        'page_title': 'My Academic Results' if not is_parent else f"Academic Results — {student.user.get_full_name()}",
        'student': student,
        'reports': reports,
        'exams_list': exams_list,
        'selected_exam': selected_exam,
        'overall_metrics': overall_metrics,
    }
    return render(request, 'students/student_results.html', context)


@login_required
@role_required('student')
def student_timetable(request):
    """
    Renders the weekly class routine/timetable for the logged-in student.
    Filterable by day of week or viewing full week schedule.
    """
    try:
        student = request.user.student_profile
    except ObjectDoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('student_dashboard')

    if not student.school_class:
        messages.warning(request, "You are not assigned to any class yet.")
        timetable_qs = ClassTimetable.objects.none()
    else:
        filters = Q(school_class=student.school_class)
        if student.section:
            filters &= (Q(section=student.section) | Q(section__isnull=True))

        timetable_qs = ClassTimetable.objects.filter(filters)

        if student.academic_year and timetable_qs.filter(academic_year=student.academic_year).exists():
            timetable_qs = timetable_qs.filter(academic_year=student.academic_year)

        timetable_qs = timetable_qs.select_related(
            'subject',
            'teacher',
            'teacher__user',
            'school_class',
            'section',
            'academic_year'
        ).order_by('start_time')

    # Days ordering
    days_order = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday']
    days_display = {
        'sunday': 'Sunday',
        'monday': 'Monday',
        'tuesday': 'Tuesday',
        'wednesday': 'Wednesday',
        'thursday': 'Thursday',
        'friday': 'Friday',
        'saturday': 'Saturday',
    }

    today_day = date.today().strftime('%A').lower()

    selected_day = request.GET.get('day', '').strip().lower()
    if selected_day not in days_order:
        selected_day = ''

    timetable_by_day = {day: [] for day in days_order}
    for item in timetable_qs:
        day_key = item.day_of_week.lower()
        if day_key in timetable_by_day:
            timetable_by_day[day_key].append(item)

    days_routine = []
    for day in days_order:
        if not selected_day or selected_day == day:
            days_routine.append({
                'day_key': day,
                'day_name': days_display.get(day, day.title()),
                'is_today': (day == today_day),
                'slots': timetable_by_day[day],
                'count': len(timetable_by_day[day]),
            })

    context = {
        'page_title': 'My Class Timetable',
        'student': student,
        'days_routine': days_routine,
        'selected_day': selected_day,
        'today_day': today_day,
        'total_slots': timetable_qs.count(),
    }
    return render(request, 'students/student_timetable.html', context)


@login_required
@role_required('student')
def student_subjects(request):
    """
    Renders the subjects enrolled/assigned to the logged-in student for their class.
    Shows mark breakdown, compulsory/elective status, assigned teacher, and weekly period counts.
    """
    try:
        student = request.user.student_profile
    except ObjectDoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('student_dashboard')

    if not student.school_class:
        messages.warning(request, "You are not assigned to any class yet.")
        subject_cards = []
    else:
        # Fetch Subject-Class Mappings for student's class
        mappings = SubjectClassMapping.objects.filter(
            school_class=student.school_class
        ).select_related('subject', 'subject__level')

        if student.academic_year and mappings.filter(academic_year=student.academic_year).exists():
            mappings = mappings.filter(academic_year=student.academic_year)

        if mappings.exists():
            subjects_list = [m.subject for m in mappings]
            compulsory_map = {m.subject_id: m.is_compulsory for m in mappings}
        else:
            subjects_list = list(Subject.objects.filter(level=student.level, status='active'))
            compulsory_map = {s.id: not s.is_elective for s in subjects_list}

        # Fetch Teacher Assignments for student's class and section
        teacher_assignments = TeacherSubjectAssignment.objects.filter(
            school_class=student.school_class
        )
        if student.section:
            teacher_assignments = teacher_assignments.filter(
                Q(section=student.section) | Q(section__isnull=True)
            )
        teacher_assignments = teacher_assignments.select_related('teacher', 'teacher__user')

        teacher_map = {ta.subject_id: ta.teacher for ta in teacher_assignments}

        # Fetch weekly period count from ClassTimetable
        timetable_slots = ClassTimetable.objects.filter(
            school_class=student.school_class
        )
        if student.section:
            timetable_slots = timetable_slots.filter(
                Q(section=student.section) | Q(section__isnull=True)
            )

        periods_map = {}
        for slot in timetable_slots:
            periods_map[slot.subject_id] = periods_map.get(slot.subject_id, 0) + 1

        subject_cards = []
        for subj in subjects_list:
            subject_cards.append({
                'subject': subj,
                'is_compulsory': compulsory_map.get(subj.id, True),
                'teacher': teacher_map.get(subj.id),
                'weekly_periods': periods_map.get(subj.id, 0),
            })

    context = {
        'page_title': 'My Enrolled Subjects',
        'student': student,
        'subject_cards': subject_cards,
        'total_subjects': len(subject_cards),
    }
    return render(request, 'students/student_subjects.html', context)


@login_required
@role_required('student')
def student_exam_schedule(request):
    """
    Renders published exam routines and schedules for the logged-in student.
    Filtered by student's school_class and section.
    """
    try:
        student = request.user.student_profile
    except ObjectDoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('student_dashboard')

    if not student.school_class:
        messages.warning(request, "You are not assigned to any class yet.")
        exam_groups = []
        available_exams = []
        selected_exam = None
    else:
        filters = Q(school_class=student.school_class)
        if student.section:
            filters &= (Q(section=student.section) | Q(section__isnull=True))

        schedules_qs = ExamSchedule.objects.filter(filters).select_related(
            'exam',
            'subject',
            'school_class',
            'section'
        ).order_by('exam_date', 'start_time')

        available_exams = Exam.objects.filter(
            schedules__school_class=student.school_class
        ).distinct()

        selected_exam_id = request.GET.get('exam_id', '').strip()
        selected_exam = None
        if selected_exam_id:
            try:
                selected_exam = available_exams.get(id=selected_exam_id)
                schedules_qs = schedules_qs.filter(exam=selected_exam)
            except (ValueError, ObjectDoesNotExist):
                selected_exam = None

        grouped = {}
        for item in schedules_qs:
            ex = item.exam
            if ex not in grouped:
                grouped[ex] = {
                    'exam': ex,
                    'schedules': [],
                    'start_date': item.exam_date,
                    'end_date': item.exam_date,
                }
            grouped[ex]['schedules'].append(item)
            if item.exam_date < grouped[ex]['start_date']:
                grouped[ex]['start_date'] = item.exam_date
            if item.exam_date > grouped[ex]['end_date']:
                grouped[ex]['end_date'] = item.exam_date

        exam_groups = list(grouped.values())

    context = {
        'page_title': 'Examination Routine & Schedule',
        'student': student,
        'exam_groups': exam_groups,
        'available_exams': available_exams,
        'selected_exam': selected_exam,
    }
    return render(request, 'students/student_exam_schedule.html', context)


@login_required
@role_required('student')
def student_leave_request(request):
    """
    Handles leave application submission and displays leave history for logged-in student.
    """
    try:
        student = request.user.student_profile
    except ObjectDoesNotExist:
        messages.error(request, "Student profile not found.")
        return redirect('student_dashboard')

    if request.method == 'POST':
        leave_type = request.POST.get('leave_type', 'sick').strip()
        start_date_str = request.POST.get('start_date', '').strip()
        end_date_str = request.POST.get('end_date', '').strip()
        reason = request.POST.get('reason', '').strip()

        if not start_date_str or not end_date_str or not reason:
            messages.error(request, "Please fill in all required fields (Start Date, End Date, and Reason).")
        else:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                if end_date < start_date:
                    messages.error(request, "End date cannot be earlier than start date.")
                else:
                    StudentLeaveRequest.objects.create(
                        student=student,
                        leave_type=leave_type,
                        start_date=start_date,
                        end_date=end_date,
                        reason=reason,
                        status='pending'
                    )
                    messages.success(request, "Your leave application has been submitted successfully!")
                    return redirect('student_leave_request')
            except ValueError:
                messages.error(request, "Invalid date format submitted.")

    leave_history = StudentLeaveRequest.objects.filter(student=student).order_by('-applied_on')

    total_applied = leave_history.count()
    approved_count = leave_history.filter(status='approved').count()
    pending_count = leave_history.filter(status='pending').count()
    rejected_count = leave_history.filter(status='rejected').count()

    context = {
        'page_title': 'Apply for Leave',
        'student': student,
        'leave_history': leave_history,
        'total_applied': total_applied,
        'approved_count': approved_count,
        'pending_count': pending_count,
        'rejected_count': rejected_count,
        'today_date': date.today().strftime('%Y-%m-%d'),
    }
    return render(request, 'students/student_leave_request.html', context)



@login_required
@role_required('student', 'parent')
def individual_student_attendance(request):
    """
    Student can view ONLY their own attendance.
    Parents can view attendance for their linked children.
    """
    is_parent = False
    children = []

    if getattr(request.user, 'role', '') == 'parent' or hasattr(request.user, 'parent_profile'):
        is_parent = True
        try:
            profile = request.user.parent_profile
            children = profile.students.select_related('user', 'school_class', 'section', 'academic_year').all()
        except ObjectDoesNotExist:
            children = []

        if not children.exists():
            messages.error(request, "No linked student profile found for your parent account.")
            return redirect('parent_dashboard')

        child_id = request.GET.get('child_id') or request.GET.get('student_id')
        student = None
        if child_id and child_id.isdigit():
            student = children.filter(id=child_id).first()
        if not student:
            student = children.first()
    else:
        student = get_object_or_404(
            Student.objects.select_related(
                'user',
                'school_class',
                'section',
            ),
            user=request.user
        )

    # Optional status filter
    selected_status = request.GET.get('status', '').strip().lower()

    valid_statuses = {
        AttendanceRecord.STATUS_PRESENT,
        AttendanceRecord.STATUS_ABSENT,
        AttendanceRecord.STATUS_LATE,
        AttendanceRecord.STATUS_LEAVE,
    }

    if selected_status not in valid_statuses:
        selected_status = ''

    attendance_records = (
        AttendanceRecord.objects
        .filter(student=student)
        .select_related(
            'attendance_session',
            'attendance_session__academic_year',
            'attendance_session__school_class',
            'attendance_session__section',
            'attendance_session__marked_by',
            'attendance_session__marked_by__user',
        )
        .order_by(
            '-attendance_session__date',
            '-attendance_session__id',
        )
    )

    if selected_status:
        attendance_records = attendance_records.filter(
            status=selected_status
        )

    summary = AttendanceRecord.objects.filter(
        student=student
    ).aggregate(
        total=Count('id'),
        present=Count('id', filter=Q(status=AttendanceRecord.STATUS_PRESENT)),
        absent=Count('id', filter=Q(status=AttendanceRecord.STATUS_ABSENT)),
        late=Count('id', filter=Q(status=AttendanceRecord.STATUS_LATE)),
        leave=Count('id', filter=Q(status=AttendanceRecord.STATUS_LEAVE)),
    )

    total_sessions = summary['total'] or 0
    present_count = summary['present'] or 0
    absent_count = summary['absent'] or 0
    late_count = summary['late'] or 0
    leave_count = summary['leave'] or 0

    attendance_percentage = (
        round((present_count / total_sessions) * 100, 2)
        if total_sessions > 0
        else 0
    )

    def percentage(value):
        if total_sessions == 0:
            return 0
        return round((value / total_sessions) * 100, 1)

    base_template = 'base/parent_base.html' if is_parent else 'base/student_base.html'

    context = {
        'base_template': base_template,
        'is_parent': is_parent,
        'children': children,
        # Student
        'student': student,

        # Records
        'attendance_records': attendance_records,
        'selected_status': selected_status,

        # Summary counts
        'total_sessions': total_sessions,
        'total_attendance': total_sessions,
        'present_count': present_count,
        'absent_count': absent_count,
        'late_count': late_count,
        'leave_count': leave_count,

        # Percentages
        'attendance_percentage': attendance_percentage,
        'present_pct': percentage(present_count),
        'absent_pct': percentage(absent_count),
        'late_pct': percentage(late_count),
        'leave_pct': percentage(leave_count),
        'present_percentage': percentage(present_count),
        'absent_percentage': percentage(absent_count),
        'late_percentage': percentage(late_count),
        'leave_percentage': percentage(leave_count),
    }

    return render(
        request,
        'students/individual_student_attendance.html',
        context
    )


@role_required("admin")
@require_http_methods(["GET", "POST"])
def import_students(request):

    report = None

    if request.method == "POST":

        form = StudentExcelImportForm(
            request.POST,
            request.FILES,
        )

        if form.is_valid():

            excel_file = form.cleaned_data[
                "excel_file"
            ]

            report = process_student_excel_import(
                file_obj=excel_file,
                request=request,
            )

            # Store failed rows for download.
            request.session[
                "student_import_failed_rows"
            ] = report.get(
                "failed_rows",
                [],
            )

            if report.get(
                "error_message"
            ):

                messages.error(
                    request,
                    report[
                        "error_message"
                    ],
                )

            elif report["failed"] == 0:

                messages.success(
                    request,
                    (
                        f"Successfully imported "
                        f"{report['imported']} "
                        "student(s). "
                        f"{report['email_sent_students']} "
                        "student credential email(s) "
                        "sent."
                    ),
                )

            else:

                messages.warning(
                    request,
                    (
                        f"Import completed: "
                        f"{report['imported']} "
                        "successful, "
                        f"{report['failed']} "
                        "failed."
                    ),
                )

        else:

            for error in form.errors.get(
                "excel_file",
                [],
            ):

                messages.error(
                    request,
                    error,
                )

    else:

        form = StudentExcelImportForm()

    return render(
        request,
        "students/student_import.html",
        {
            "form": form,
            "report": report,
        },
    )


@role_required("admin")
@require_GET
def download_failed_rows(request):

    failed_rows = request.session.get(
        "student_import_failed_rows",
        [],
    )

    if not failed_rows:

        messages.warning(
            request,
            "No failed rows available.",
        )

        return redirect(
            "import_students"
        )

    workbook = openpyxl.Workbook()

    worksheet = workbook.active

    worksheet.title = "Failed Rows"

    headers = [
        "Row Number",
        "Username",
        "Email",
        "First Name",
        "Last Name",
        "Class",
        "Section",
        "Parent Email",
        "Failure Reason",
    ]

    worksheet.append(headers)

    for cell in worksheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="DC2626",
        )

        cell.alignment = Alignment(
            horizontal="center"
        )

    for failed in failed_rows:

        data = failed.get(
            "data",
            {},
        )

        worksheet.append(
            [
                failed.get(
                    "row_num",
                    "",
                ),

                data.get(
                    "username",
                    "",
                ),

                data.get(
                    "email",
                    "",
                ),

                data.get(
                    "first_name",
                    "",
                ),

                data.get(
                    "last_name",
                    "",
                ),

                data.get(
                    "school_class",
                    "",
                ),

                data.get(
                    "section",
                    "",
                ),

                data.get(
                    "parent_email",
                    "",
                ),

                failed.get(
                    "reason",
                    "",
                ),
            ]
        )

    widths = {
        "A": 12,
        "B": 25,
        "C": 35,
        "D": 20,
        "E": 20,
        "F": 15,
        "G": 15,
        "H": 35,
        "I": 80,
    }

    for column, width in widths.items():

        worksheet.column_dimensions[
            column
        ].width = width

    response = HttpResponse(
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

    response[
        "Content-Disposition"
    ] = (
        'attachment; '
        'filename="student_import_failed_rows.xlsx"'
    )

    workbook.save(response)

    return response


@role_required("admin")
@require_GET
def download_student_import_template(request):

    workbook = openpyxl.Workbook()

    worksheet = workbook.active
    worksheet.title = "Students"

    instructions = workbook.create_sheet(
        "Instructions"
    )

    # IMPORTANT:
    # No student_id / parent_id.
    headers = [
        "username",
        "email",
        "first_name",
        "last_name",
        "gender",
        "date_of_birth",
        "contact_no",
        "address",
        "level",
        "school_class",
        "section",
        "roll_no",
        "faculty",
        "shift",
        "admission_date",
        "academic_year",
        "status",

        "parent_email",
        "parent_first_name",
        "parent_last_name",
        "parent_username",
        "parent_gender",
        "parent_relation",
        "parent_contact_no",
        "parent_occupation",
        "parent_address",
        "parent_status",
    ]

    worksheet.append(headers)

    # --------------------------------------------------------
    # Header style
    # --------------------------------------------------------

    for cell in worksheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="4F46E5",
        )

        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    # --------------------------------------------------------
    # Example row
    # --------------------------------------------------------

    example = [
        "john.doe",
        "john.doe@gmail.com",
        "John",
        "Doe",
        "male",
        "2010-05-15",
        "9812345678",
        "Kathmandu",
        "secondary",
        "10",
        "A",
        "1",
        "",
        "",
        "2026-04-15",
        "2026-2027",
        "active",

        "robert.doe@gmail.com",
        "Robert",
        "Doe",
        "robert.doe",
        "male",
        "father",
        "9800000000",
        "Engineer",
        "Kathmandu",
        "active",
    ]

    worksheet.append(example)

    # --------------------------------------------------------
    # Instructions
    # --------------------------------------------------------

    instructions.append(
        [
            "SmartSchool ERP - Student Import Instructions"
        ]
    )

    instructions["A1"].font = Font(
        bold=True,
        size=16,
    )

    instruction_data = [

        [
            "Student ID",
            "DO NOT include. It is automatically generated.",
        ],

        [
            "Parent ID",
            "DO NOT include. It is automatically generated.",
        ],

        [
            "Username",
            "Required and unique.",
        ],

        [
            "Email",
            "Student's Gmail/email. Credentials are sent here.",
        ],

        [
            "Gender",
            "male, female, or other.",
        ],

        [
            "Date of Birth",
            "Use YYYY-MM-DD.",
        ],

        [
            "Level",
            "Must match an existing Level in database.",
        ],

        [
            "Class",
            "Must exist and belong to selected Level.",
        ],

        [
            "Section",
            "Must belong to selected Class.",
        ],

        [
            "Roll Number",
            "Must be unique within Class + Section.",
        ],

        [
            "Faculty",
            "Required for +2 students.",
        ],

        [
            "Shift",
            "For +2: morning or day.",
        ],

        [
            "Admission Date",
            "Use YYYY-MM-DD.",
        ],

        [
            "Academic Year",
            "Must exist in database.",
        ],

        [
            "Parent Email",
            "Used to find an existing parent.",
        ],

        [
            "Existing Parent",
            "If parent email exists, student is linked to that parent.",
        ],

        [
            "New Parent",
            "If email does not exist, a new parent account is created.",
        ],

        [
            "Parent Password",
            "Automatically generated and emailed to the new parent.",
        ],

        [
            "Student Password",
            "Automatically generated and emailed to the student.",
        ],

        [
            "First Login",
            "Student and new parent must change password after first login.",
        ],
    ]

    for row in instruction_data:
        instructions.append(row)

    instructions.column_dimensions[
        "A"
    ].width = 25

    instructions.column_dimensions[
        "B"
    ].width = 90

    # --------------------------------------------------------
    # Data validation
    # --------------------------------------------------------

    gender_validation = DataValidation(
        type="list",
        formula1='"male,female,other"',
        allow_blank=False,
    )

    status_validation = DataValidation(
        type="list",
        formula1=(
            '"active,inactive,passed_out,transferred"'
        ),
        allow_blank=False,
    )

    parent_status_validation = DataValidation(
        type="list",
        formula1='"active,inactive"',
        allow_blank=False,
    )

    shift_validation = DataValidation(
        type="list",
        formula1='"morning,day"',
        allow_blank=True,
    )

    relation_validation = DataValidation(
        type="list",
        formula1=(
            '"father,mother,guardian,brother,sister"'
        ),
        allow_blank=False,
    )

    worksheet.add_data_validation(
        gender_validation
    )

    worksheet.add_data_validation(
        status_validation
    )

    worksheet.add_data_validation(
        parent_status_validation
    )

    worksheet.add_data_validation(
        shift_validation
    )

    worksheet.add_data_validation(
        relation_validation
    )

    # F = gender
    gender_validation.add("E2:E5000")

    # Q = student status
    status_validation.add("Q2:Q5000")

    # N = shift
    shift_validation.add("N2:N5000")

    # V = parent gender
    gender_validation.add("V2:V5000")

    # W = parent relation
    relation_validation.add("W2:W5000")

    # Z = parent status
    parent_status_validation.add(
        "Z2:Z5000"
    )

    worksheet.freeze_panes = "A2"

    worksheet.auto_filter.ref = "A1:AA5000"

    # --------------------------------------------------------
    # Column widths
    # --------------------------------------------------------

    widths = {
        "A": 24,
        "B": 32,
        "C": 18,
        "D": 18,
        "E": 12,
        "F": 15,
        "G": 18,
        "H": 30,
        "I": 18,
        "J": 15,
        "K": 15,
        "L": 12,
        "M": 18,
        "N": 15,
        "O": 18,
        "P": 18,
        "Q": 18,

        "R": 32,
        "S": 20,
        "T": 20,
        "U": 24,
        "V": 15,
        "W": 18,
        "X": 20,
        "Y": 25,
        "Z": 30,
        "AA": 18,
    }

    for column, width in widths.items():

        worksheet.column_dimensions[
            column
        ].width = width

    response = HttpResponse(
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

    response[
        "Content-Disposition"
    ] = (
        'attachment; '
        'filename="smartschool_student_import_template.xlsx"'
    )

    workbook.save(response)

    return response




@role_required("admin")
def inactive_alumni_students(request):
    """
    Show only:

    - Inactive students
    - Alumni students
    - Students whose login account is inactive

    This also catches old records where:
        User.is_active = False
        but Student.status is still active.
    """

    # ========================================================
    # BASE QUERY
    # ========================================================

    students = (
        Student.objects
        .select_related(
            "user",
            "level",
            "school_class",
            "section",
        )
        .filter(
            Q(status="inactive")
            |
            Q(status="alumni")
            |
            Q(user__is_active=False)
        )
        .distinct()
        .order_by(
            "user__first_name",
            "user__last_name",
        )
    )

    # ========================================================
    # SEARCH
    # ========================================================

    search = request.GET.get(
        "search",
        ""
    ).strip()

    if search:

        students = students.filter(
            Q(
                user__first_name__icontains=search
            )
            |
            Q(
                user__last_name__icontains=search
            )
            |
            Q(
                user__email__icontains=search
            )
            |
            Q(
                student_id__icontains=search
            )
            |
            Q(
                roll_no__icontains=search
            )
        )

    # ========================================================
    # STATUS FILTER
    # ========================================================

    selected_status = request.GET.get(
        "status",
        ""
    ).strip().lower()

    if selected_status == "inactive":

        students = students.filter(
            Q(status="inactive")
            |
            (
                Q(user__is_active=False)
                &
                ~Q(status="alumni")
            )
        ).distinct()

    elif selected_status == "alumni":

        students = students.filter(
            status="alumni"
        )

    # ========================================================
    # INACTIVE COUNT
    # ========================================================

    inactive_count = (
        Student.objects
        .filter(
            Q(status="inactive")
            |
            (
                Q(user__is_active=False)
                &
                ~Q(status="alumni")
            )
        )
        .distinct()
        .count()
    )

    # ========================================================
    # ALUMNI COUNT
    # ========================================================

    alumni_count = (
        Student.objects
        .filter(
            status="alumni"
        )
        .count()
    )

    # ========================================================
    # TOTAL
    # ========================================================

    total_count = (
        inactive_count
        + alumni_count
    )

    # ========================================================
    # CONTEXT
    # ========================================================

    context = {

        "students":
            students,

        "inactive_count":
            inactive_count,

        "alumni_count":
            alumni_count,

        "total_count":
            total_count,

        "search":
            search,

        "selected_status":
            selected_status,
    }

    return render(
        request,
        "students/inactive_alumni_students.html",
        context,
    )



@role_required("admin")
@transaction.atomic
def toggle_user_status(request, pk):
    """
    Activate or deactivate a user.

    STUDENT SYNCHRONIZATION
    -----------------------
    If the user is a student:

        Deactivate:
            User.is_active = False
            Student.status = "inactive"

        Activate:
            User.is_active = True
            Student.status = "active"

        Alumni:
            Student.status remains "alumni"

    Other users:
        Only User.is_active is changed.

    The student's student_id is never changed.
    """

    # ========================================================
    # ONLY POST REQUEST ALLOWED
    # ========================================================

    if request.method != "POST":
        return redirect("user_list")

    # ========================================================
    # GET USER
    # ========================================================

    user = get_object_or_404(
        User,
        pk=pk
    )

    # ========================================================
    # PREVENT SELF DEACTIVATION
    # ========================================================

    if user == request.user:

        messages.error(
            request,
            "You cannot deactivate your own account."
        )

        return redirect("user_list")

    # ========================================================
    # STUDENT USER
    # ========================================================

    if user.role == "student":

        student = (
            Student.objects
            .select_related("user")
            .filter(user=user)
            .first()
        )

        # ----------------------------------------------------
        # STUDENT PROFILE NOT FOUND
        # ----------------------------------------------------

        if not student:

            # Still toggle the user account.
            user.is_active = not user.is_active

            user.save(
                update_fields=["is_active"]
            )

            if user.is_active:

                messages.success(
                    request,
                    f"{user.get_full_name() or user.username} "
                    "has been activated."
                )

            else:

                messages.success(
                    request,
                    f"{user.get_full_name() or user.username} "
                    "has been deactivated."
                )

            return redirect("user_list")

        # ====================================================
        # DEACTIVATE STUDENT
        # ====================================================

        if user.is_active:

            user.is_active = False

            user.save(
                update_fields=["is_active"]
            )

            # -----------------------------------------------
            # IMPORTANT
            # -----------------------------------------------
            # Alumni should remain alumni.
            #
            # Only active students become inactive.
            # -----------------------------------------------

            if student.status != "alumni":

                student.status = "inactive"

                student.save(
                    update_fields=["status"]
                )

            messages.success(
                request,
                f"{user.get_full_name() or user.username} "
                "has been deactivated."
            )

        # ====================================================
        # ACTIVATE STUDENT
        # ====================================================

        else:

            user.is_active = True

            user.save(
                update_fields=["is_active"]
            )

            # -----------------------------------------------
            # Do NOT change alumni -> active.
            #
            # Only inactive -> active.
            # -----------------------------------------------

            if student.status == "inactive":

                student.status = "active"

                student.save(
                    update_fields=["status"]
                )

            messages.success(
                request,
                f"{user.get_full_name() or user.username} "
                "has been activated."
            )

        return redirect("user_list")

    # ========================================================
    # NON-STUDENT USER
    # ========================================================

    user.is_active = not user.is_active

    user.save(
        update_fields=["is_active"]
    )

    if user.is_active:

        messages.success(
            request,
            f"{user.get_full_name() or user.username} "
            "has been activated."
        )

    else:

        messages.success(
            request,
            f"{user.get_full_name() or user.username} "
            "has been deactivated."
        )

    return redirect("user_list")