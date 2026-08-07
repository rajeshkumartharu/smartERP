import json
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist

from apps.core.decorators import role_required
from apps.academics.models import (
    AcademicYear, SchoolClass, Section, Subject, Exam, MarkEntry
)
from .selectors import (
    get_teacher_classes, get_teacher_sections, get_teacher_subjects,
    get_students, get_existing_marks, get_exams_for_selection
)
from .services import bulk_save_marks, calculate_total, calculate_percentage, calculate_grade
from .forms import MarksEntryFilterForm, MarksEntryForm


def _get_teacher_profile(request):
    """Helper to safely fetch Teacher profile for current user if applicable."""
    if hasattr(request.user, 'teacher_profile'):
        return request.user.teacher_profile
    return None


@role_required('teacher', 'admin')
def teacher_marks_entry(request):
    """
    Main single-page Teacher Marks Entry view.
    Renders filter header card, table container, and action buttons.
    """
    teacher = _get_teacher_profile(request)
    current_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()
    academic_years = AcademicYear.objects.all().order_by('-start_date')

    filter_form = MarksEntryFilterForm(teacher=teacher or request.user)

    # Initial dropdown choices directly from DB
    classes = get_teacher_classes(teacher=teacher if not request.user.is_superuser else None, academic_year=current_year)
    if not classes.exists():
        classes = SchoolClass.objects.all().order_by('order', 'name')

    sections = Section.objects.all().select_related('school_class').order_by('school_class__name', 'name')
    subjects = Subject.objects.filter(status='active').order_by('name')
    exams = get_exams_for_selection(academic_year=current_year)
    if not exams.exists():
        exams = Exam.objects.all().order_by('-start_date')

    context = {
        'page_title': 'Teacher Marks Entry',
        'current_academic_year': current_year,
        'academic_years': academic_years,
        'filter_form': filter_form,
        'classes': classes,
        'sections': sections,
        'subjects': subjects,
        'exams': exams,
    }
    return render(request, 'teachers/teacher_marks_entry.html', context)


@role_required('teacher', 'admin')
@require_http_methods(["GET"])
def load_students(request):
    """
    AJAX GET view returning student list for class/section/subject/exam with pre-filled marks if present.
    """
    try:
        academic_year_id = request.GET.get('academic_year')
        school_class_id = request.GET.get('school_class')
        section_id = request.GET.get('section')
        subject_id = request.GET.get('subject')
        exam_id = request.GET.get('exam')

        if not (academic_year_id and school_class_id and subject_id and exam_id):
            return JsonResponse({
                'status': 'error',
                'message': 'Academic Year, Class, Subject, and Exam are required filters.'
            }, status=400)

        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        school_class = get_object_or_404(SchoolClass, pk=school_class_id)
        subject = get_object_or_404(Subject, pk=subject_id)
        exam = get_object_or_404(Exam, pk=exam_id)

        section = None
        if section_id and section_id not in ('', 'null', 'undefined'):
            section = get_object_or_404(Section, pk=section_id)

        students_qs = get_students(school_class=school_class, section=section, academic_year=academic_year)
        existing_marks_map = get_existing_marks(
            academic_year=academic_year,
            school_class=school_class,
            section=section,
            subject=subject,
            exam=exam
        )

        students_data = []
        for student in students_qs:
            existing = existing_marks_map.get(student.id)

            photo_url = student.profile_image.url if student.profile_image else None

            students_data.append({
                'student_id': student.id,
                'student_code': student.student_id,
                'roll_no': student.roll_no or str(student.id),
                'full_name': student.user.get_full_name() or student.user.username,
                'photo_url': photo_url,
                'theory_marks': float(existing.theory_marks) if (existing and existing.theory_marks is not None) else '',
                'practical_marks': float(existing.practical_marks) if (existing and existing.practical_marks is not None) else '',
                'total_marks': float(existing.total_marks) if (existing and existing.total_marks is not None) else 0.0,
                'percentage': float(existing.percentage) if (existing and existing.percentage is not None) else 0.0,
                'grade': existing.grade if existing else '',
                'remarks': existing.remarks if existing else '',
                'status': existing.status if existing else 'draft',
                'entry_id': existing.id if existing else None
            })

        has_practical = subject.full_marks > 75 or getattr(subject, 'has_practical', True)

        return JsonResponse({
            'status': 'success',
            'students': students_data,
            'subject_meta': {
                'id': subject.id,
                'name': subject.name,
                'code': subject.code,
                'full_marks': float(subject.full_marks),
                'pass_marks': float(subject.pass_marks),
                'has_practical': has_practical,
                'max_theory': 75.0,
                'max_practical': 25.0,
            }
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)


@role_required('teacher', 'admin')
@require_http_methods(["POST"])
def save_marks(request):
    """
    AJAX POST view for bulk saving marks atomically.
    Expects JSON body with filter keys & student marks array.
    """
    try:
        data = json.loads(request.body.decode('utf-8'))

        academic_year_id = data.get('academic_year')
        school_class_id = data.get('school_class')
        section_id = data.get('section')
        subject_id = data.get('subject')
        exam_id = data.get('exam')
        marks_status = data.get('status', 'draft')
        students_marks = data.get('marks', [])

        if not (academic_year_id and school_class_id and subject_id and exam_id):
            return JsonResponse({
                'status': 'error',
                'message': 'Missing filter parameters.'
            }, status=400)

        academic_year = get_object_or_404(AcademicYear, pk=academic_year_id)
        school_class = get_object_or_404(SchoolClass, pk=school_class_id)
        subject = get_object_or_404(Subject, pk=subject_id)
        exam = get_object_or_404(Exam, pk=exam_id)

        section = None
        if section_id and section_id not in ('', 'null', 'undefined'):
            section = get_object_or_404(Section, pk=section_id)

        teacher = _get_teacher_profile(request)

        saved_total, updated_cnt, created_cnt, errors = bulk_save_marks(
            teacher=teacher,
            academic_year=academic_year,
            school_class=school_class,
            section=section,
            subject=subject,
            exam=exam,
            marks_data=students_marks,
            status=marks_status
        )

        if errors:
            return JsonResponse({
                'status': 'partial_success',
                'message': f"Saved {saved_total} mark records with some warnings.",
                'saved_count': saved_total,
                'errors': errors
            })

        return JsonResponse({
            'status': 'success',
            'message': f"Successfully saved marks for {saved_total} students ({created_cnt} created, {updated_cnt} updated).",
            'saved_count': saved_total
        })
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': f"Failed to save marks: {str(e)}"
        }, status=500)


@role_required('teacher', 'admin')
def edit_marks(request, pk):
    """
    View / Endpoint for editing a specific MarkEntry record.
    """
    mark_entry = get_object_or_404(MarkEntry, pk=pk)

    if request.method == 'POST':
        form = MarksEntryForm(request.POST, instance=mark_entry)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.total_marks = calculate_total(entry.theory_marks, entry.practical_marks)
            full_m = entry.subject.full_marks if entry.subject else 100
            entry.percentage = calculate_percentage(entry.total_marks, full_m)
            entry.grade = calculate_grade(entry.percentage)
            entry.save()
            messages.success(request, f"Updated marks for {entry.student}.")
            return redirect('teacher_marks_entry')
    else:
        form = MarksEntryForm(instance=mark_entry)

    return render(request, 'teachers/edit_marks.html', {
        'form': form,
        'mark_entry': mark_entry,
        'page_title': f"Edit Marks - {mark_entry.student}"
    })


@role_required('teacher', 'admin')
@require_http_methods(["POST"])
def delete_marks(request, pk):
    """
    Endpoint for deleting a mark entry record.
    """
    mark_entry = get_object_or_404(MarkEntry, pk=pk)
    student_name = str(mark_entry.student)
    mark_entry.delete()

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({
            'status': 'success',
            'message': f"Deleted mark entry for {student_name}."
        })

    messages.success(request, f"Deleted mark entry for {student_name}.")
    return redirect('teacher_marks_entry')


@role_required('teacher', 'admin')
def marks_verify(request):
    """
    Marks Verification view for teachers & admins to review, verify, and publish student marks.
    """
    teacher = _get_teacher_profile(request)
    current_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()
    academic_years = AcademicYear.objects.all().order_by('-start_date')

    # Selected filter values
    year_id = request.GET.get('academic_year') or (current_year.id if current_year else None)
    class_id = request.GET.get('school_class')
    section_id = request.GET.get('section')
    subject_id = request.GET.get('subject')
    exam_id = request.GET.get('exam')
    status_filter = request.GET.get('status')

    # Bulk status action handling
    if request.method == 'POST':
        action = request.POST.get('action')
        entry_ids = request.POST.getlist('entry_ids')

        if action in ('publish_all', 'submit_all', 'draft_all') and entry_ids:
            target_status = 'published' if action == 'publish_all' else ('submitted' if action == 'submit_all' else 'draft')
            updated = MarkEntry.objects.filter(id__in=entry_ids).update(status=target_status)
            messages.success(request, f"Successfully updated {updated} mark entries to '{target_status.capitalize()}'.")
            return redirect(request.get_full_path())

    filter_form = MarksEntryFilterForm(teacher=teacher or request.user, initial={
        'academic_year': year_id,
        'school_class': class_id,
        'section': section_id,
        'subject': subject_id,
        'exam': exam_id,
    })

    classes = get_teacher_classes(teacher=teacher if not request.user.is_superuser else None, academic_year=year_id)
    exams = get_exams_for_selection(academic_year=year_id)

    marks_qs = MarkEntry.objects.all().select_related(
        'student', 'student__user', 'school_class', 'section', 'subject', 'exam', 'entered_by'
    )

    if year_id:
        marks_qs = marks_qs.filter(academic_year_id=year_id)
    if class_id:
        marks_qs = marks_qs.filter(school_class_id=class_id)
    if section_id and section_id not in ('', 'null'):
        marks_qs = marks_qs.filter(section_id=section_id)
    if subject_id:
        marks_qs = marks_qs.filter(subject_id=subject_id)
    if exam_id:
        marks_qs = marks_qs.filter(exam_id=exam_id)
    if status_filter:
        marks_qs = marks_qs.filter(status=status_filter)

    marks_qs = marks_qs.order_by('student__roll_no', 'student__user__first_name')

    # Summary Stats
    total_count = marks_qs.count()
    draft_count = marks_qs.filter(status='draft').count()
    submitted_count = marks_qs.filter(status='submitted').count()
    published_count = marks_qs.filter(status='published').count()

    context = {
        'page_title': 'Marks Verification',
        'current_academic_year': current_year,
        'academic_years': academic_years,
        'filter_form': filter_form,
        'classes': classes,
        'exams': exams,
        'marks_entries': marks_qs,
        'total_count': total_count,
        'draft_count': draft_count,
        'submitted_count': submitted_count,
        'published_count': published_count,
        'selected_filters': {
            'academic_year': str(year_id) if year_id else '',
            'school_class': str(class_id) if class_id else '',
            'section': str(section_id) if section_id else '',
            'subject': str(subject_id) if subject_id else '',
            'exam': str(exam_id) if exam_id else '',
            'status': str(status_filter) if status_filter else '',
        }
    }
    return render(request, 'teachers/marks_verify.html', context)



# Keep existing teacher dashboard view
@role_required('teacher')
def teacher_dashboard(request):
    try:
        profile = request.user.teacher_profile
    except ObjectDoesNotExist:
        profile = None

    assigned_classes = []
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    if profile and active_year:
        from apps.academics.models import TeacherSubjectAssignment, Assessment
        assigned_classes = TeacherSubjectAssignment.objects.filter(
            teacher=profile,
            academic_year=active_year
        ).select_related('school_class', 'section', 'subject')

        created_assessments = Assessment.objects.filter(
            created_by=profile,
            term__academic_year=active_year
        ).select_related('school_class', 'section', 'subject', 'term')
    else:
        created_assessments = []

    context = {
        'page_title': 'Teacher Dashboard',
        'profile': profile,
        'assigned_classes': assigned_classes,
        'created_assessments': created_assessments,
        'active_year': active_year,
    }
    return render(request, 'dashboard/teacher_dashboard.html', context)