import json
from django.shortcuts import render, get_object_or_404, redirect

from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist

from apps.core.decorators import role_required
from apps.academics.models import AcademicYear


def _get_teacher_profile(request):
    """Helper to safely fetch Teacher profile for current user if applicable."""
    if hasattr(request.user, 'teacher_profile'):
        return request.user.teacher_profile
    return None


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


@role_required('teacher')
def teacher_profile(request):
    try:
        profile = request.user.teacher_profile
    except ObjectDoesNotExist:
        messages.error(request, "Teacher profile not found.")
        return redirect('teacher_dashboard')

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
        return redirect('teacher_profile')

    from apps.academics.models import TeacherSubjectAssignment
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()
    assigned_subjects = TeacherSubjectAssignment.objects.filter(
        teacher=profile
    ).select_related('school_class', 'section', 'subject', 'academic_year')

    context = {
        'page_title': 'My Profile',
        'teacher': profile,
        'assigned_subjects': assigned_subjects,
        'active_year': active_year,
    }
    return render(request, 'teachers/teacher_profile.html', context)






