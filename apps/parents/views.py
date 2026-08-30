from decimal import Decimal
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist


from apps.core.decorators import role_required
from apps.academics.models import AcademicYear, Exam, MarkEntry, StudentEvaluation
from apps.attendances.models import AttendanceRecord
from apps.attendances.selectors import get_student_attendance_summary
from apps.performances.academic_service import fetch_student_academic_metrics
from apps.performances.status_engine import compute_student_status_with_ai



@login_required
@role_required('parent')
def parent_dashboard(request):
    try:
        profile = request.user.parent_profile
        children = profile.students.select_related('user', 'school_class', 'section', 'level', 'academic_year').all()
    except ObjectDoesNotExist:
        profile = None
        children = []

    selected_child = None
    academic_metrics = None
    attendance_data = None
    exam_reports = []
    available_exams = []
    selected_exam_id = request.GET.get('exam_id', '').strip()
    selected_exam = None
    attendance_records = []
    evaluation = None

    if children.exists():
        child_id = request.GET.get('child_id')
        if child_id and child_id.isdigit():
            selected_child = children.filter(id=child_id).first()
        if not selected_child:
            selected_child = children.first()

    if selected_child:
        current_year = selected_child.academic_year or AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

        # 1. Academic Performance Metrics
        academic_metrics = fetch_student_academic_metrics(selected_child, current_year)

        # 2. Published Examination Results
        published_marks_qs = MarkEntry.objects.filter(
            student=selected_child,
            status='published'
        ).select_related('subject', 'exam', 'academic_year', 'school_class', 'section')

        available_exams = Exam.objects.filter(
            mark_entries__student=selected_child,
            mark_entries__status='published'
        ).distinct()

        if selected_exam_id and selected_exam_id.isdigit():
            try:
                selected_exam = available_exams.get(id=selected_exam_id)
                published_marks_qs = published_marks_qs.filter(exam=selected_exam)
            except Exam.DoesNotExist:
                selected_exam = None

        published_marks_qs = published_marks_qs.order_by('-exam__start_date', 'subject__name')

        exam_groups = {}
        for mark in published_marks_qs:
            ex = mark.exam
            if ex not in exam_groups:
                exam_groups[ex] = {
                    'exam': ex,
                    'marks': [],
                    'total_obtained': Decimal('0.00'),
                    'total_max': Decimal('0.00'),
                    'gpa_sum': Decimal('0.00'),
                    'subject_count': 0,
                    'has_failed': False,
                }
            exam_groups[ex]['marks'].append(mark)
            exam_groups[ex]['total_obtained'] += (mark.total_marks or Decimal('0.00'))
            exam_groups[ex]['total_max'] += Decimal('100.00')
            if mark.gpa:
                exam_groups[ex]['gpa_sum'] += mark.gpa
            exam_groups[ex]['subject_count'] += 1
            if (mark.percentage and mark.percentage < Decimal('35.00')) or mark.grade == 'F':
                exam_groups[ex]['has_failed'] = True

        for ex, data in exam_groups.items():
            count = data['subject_count']
            obtained = data['total_obtained']
            max_marks = data['total_max']
            avg_pct = round((obtained / max_marks * Decimal('100.00')), 2) if max_marks > 0 else Decimal('0.00')
            avg_gpa = round((data['gpa_sum'] / Decimal(str(count))), 2) if count > 0 else Decimal('0.00')
            status = 'FAIL' if data['has_failed'] else ('PASS' if avg_pct >= Decimal('35.00') else 'FAIL')

            exam_reports.append({
                'exam': ex,
                'marks': data['marks'],
                'total_obtained': obtained,
                'total_max': max_marks,
                'avg_percentage': avg_pct,
                'avg_gpa': avg_gpa,
                'status': status,
                'subject_count': count,
            })

        # 3. Attendance Metrics & Log Records
        att_summary = get_student_attendance_summary(selected_child)
        att_total = att_summary['total'] or 0
        att_present = att_summary['present'] or 0
        att_absent = att_summary['absent'] or 0
        att_late = att_summary['late'] or 0
        att_leave = att_summary['leave'] or 0

        if att_total > 0:
            eff_pres = Decimal(str(att_present)) + (Decimal(str(att_late)) * Decimal("0.5"))
            att_pct = round((eff_pres / Decimal(str(att_total))) * Decimal("100.00"), 1)
            present_pct = round((att_present / att_total) * 100, 1)
            absent_pct = round((att_absent / att_total) * 100, 1)
            late_pct = round((att_late / att_total) * 100, 1)
            leave_pct = round((att_leave / att_total) * 100, 1)
        else:
            att_pct = Decimal("100.0")
            present_pct = 0
            absent_pct = 0
            late_pct = 0
            leave_pct = 0

        attendance_data = {
            'total_days': att_total,
            'present_days': att_present,
            'absent_days': att_absent,
            'late_days': att_late,
            'leave_days': att_leave,
            'percentage': att_pct,
            'present_pct': present_pct,
            'absent_pct': absent_pct,
            'late_pct': late_pct,
            'leave_pct': leave_pct,
        }

        attendance_records = AttendanceRecord.objects.filter(
            student=selected_child
        ).select_related(
            'attendance_session',
            'attendance_session__academic_year',
            'attendance_session__school_class',
            'attendance_session__section',
            'attendance_session__marked_by',
            'attendance_session__marked_by__user'
        ).order_by(
            '-attendance_session__date',
            '-attendance_session__id'
        )[:10]

        if current_year:
            evaluation = StudentEvaluation.objects.filter(
                student=selected_child,
                academic_year=current_year
            ).first()

    from apps.core.models import Announcement
    from django.db.models import Q
    announcements = Announcement.objects.filter(
        Q(target_audience__in=['all', 'parents', 'students'])
    ).select_related('posted_by').order_by('-is_pinned', '-created_at')[:8]

    context = {
        'page_title': 'Parent Dashboard',
        'profile': profile,
        'children': children,
        'selected_child': selected_child,
        'academic_metrics': academic_metrics,
        'attendance_data': attendance_data,
        'exam_reports': exam_reports,
        'available_exams': available_exams,
        'selected_exam': selected_exam,
        'selected_exam_id': selected_exam_id,
        'attendance_records': attendance_records,
        'evaluation': evaluation,
        'announcements': announcements,
    }
    return render(request, 'dashboard/parent_dashboard.html', context)



@login_required
@role_required('parent')
def parent_profile(request):
    """
    Renders and manages the logged-in parent's profile details and linked children roster.
    """
    try:
        profile = request.user.parent_profile
    except ObjectDoesNotExist:
        messages.error(request, "Parent profile not found.")
        return redirect('parent_dashboard')

    user = request.user

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        contact_no = request.POST.get('contact_no', '').strip()
        occupation = request.POST.get('occupation', '').strip()
        address = request.POST.get('address', '').strip()
        relation = request.POST.get('relation', profile.relation)
        gender = request.POST.get('gender', profile.gender)

        if not first_name:
            messages.error(request, "First name cannot be empty.")
        else:
            user.first_name = first_name
            user.last_name = last_name
            if email:
                user.email = email
            user.save(update_fields=['first_name', 'last_name', 'email'])

            profile.contact_no = contact_no
            profile.occupation = occupation
            profile.address = address
            if relation:
                profile.relation = relation
            if gender:
                profile.gender = gender

            if 'profile_image' in request.FILES:
                profile.profile_image = request.FILES['profile_image']

            profile.save()
            messages.success(request, "Your profile details have been updated successfully!")
            return redirect('parent_profile')

    children = profile.students.select_related('user', 'school_class', 'section', 'academic_year').all()

    context = {
        'page_title': 'My Profile',
        'profile': profile,
        'user': user,
        'children': children,
    }
    return render(request, 'parents/parent_profile.html', context)


@login_required
@role_required('parent')
def parent_children_status(request):
    """
    Renders comprehensive academic, attendance, and risk status evaluations for parent's linked children.
    """
    try:
        profile = request.user.parent_profile
        children = profile.students.select_related('user', 'school_class', 'section', 'academic_year').all()
    except ObjectDoesNotExist:
        profile = None
        children = []

    if not children.exists():
        messages.error(request, "No linked children profiles found.")
        return redirect('parent_dashboard')

    child_id = request.GET.get('child_id') or request.GET.get('student_id')
    selected_child = None
    if child_id and child_id.isdigit():
        selected_child = children.filter(id=child_id).first()
    if not selected_child:
        selected_child = children.first()

    evaluations_list = []
    selected_eval_data = None
    current_year = AcademicYear.objects.filter(is_current=True).first()


    for child in children:
        academic_year = child.academic_year or current_year
        academic_metrics = fetch_student_academic_metrics(child, academic_year)
        att_summary = get_student_attendance_summary(child)

        
        eval_res = compute_student_status_with_ai(
            student_name=child.user.get_full_name(),
            class_name=child.class_name,
            academic_metrics=academic_metrics,
            attendance_metrics=att_summary,
            include_ai=True
        )

        item = {
            'child': child,
            'academic_metrics': academic_metrics,
            'attendance_summary': att_summary,
            'evaluation': eval_res,
        }
        evaluations_list.append(item)

        if child.id == selected_child.id:
            selected_eval_data = item

    context = {
        'page_title': 'Children Status Evaluation',
        'profile': profile,
        'children': children,
        'selected_child': selected_child,
        'selected_eval_data': selected_eval_data,
        'evaluations_list': evaluations_list,
    }
    return render(request, 'parents/parent_children_status.html', context)