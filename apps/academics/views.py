import json
from django.db.models import Q

from decimal import (
    Decimal,
    InvalidOperation,
)
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import (
    get_object_or_404,
    render,
)
from django.db.models.fields import AutoFieldMixin
from django.urls import resolvers
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import (
    require_GET,
    require_POST,
)
from apps.core.decorators import role_required
from apps.attendances.models import ClassTeacherAssignment
from apps.teachers.models import Teacher
from apps.academics.models import MarksEntry,MarkEntry
from .services import calculate_grade_and_gpa
from apps.students.models import Student

from .models import (
    AcademicYear,
    Level,
    SchoolClass,
    Section,
    Faculty,
    Shift,
    Subject,
    SubjectClassMapping,
    TeacherSubjectAssignment,
    ClassTimetable,
    Exam,
    ExamSchedule,
)
from .forms import (
    AcademicYearForm,
    LevelForm,
    SchoolClassForm,
    SectionForm,
    FacultyForm,
    ShiftForm,
    SubjectForm,
    SubjectClassMappingForm,
    TeacherSubjectAssignmentForm,
    ClassTeacherAssignmentForm,
    ClassTimetableForm,
    ExamScheduleForm,
)


# ---------------------------------------------------------------------------
# Shared list+create helper
# ---------------------------------------------------------------------------

def _list_create_view(request, *, model, form_class, template_name,
                       list_context_name, select_related=None, active_page):
    qs = model.objects.all()
    if select_related:
        qs = qs.select_related(*select_related)

    if request.method == 'POST':
        form = form_class(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"'{obj}' created successfully.")
                return redirect(request.path)
            except Exception as exc:
                messages.error(request, f"Error saving: {exc}")
        else:
            messages.error(request, "Please fix the errors highlighted below.")
    else:
        form = form_class()

    context = {
        'form': form,
        list_context_name: qs,
        'active_page': active_page,
    }
    return render(request, template_name, context)


# ---------------------------------------------------------------------------
# 1. Academic Years
# ---------------------------------------------------------------------------

@role_required('admin')
def academic_year_list(request):
    return _list_create_view(
        request,
        model=AcademicYear,
        form_class=AcademicYearForm,
        template_name='academics/academic_year_list.html',
        list_context_name='academic_years',
        active_page='academic_years',
    )

@role_required('admin')
def delete_academic_year(request, year_id):
    """
    Deletes a single Academic Year.
    Restricted to POST only (the template's delete form already enforces this
    and confirms via JS), and blocks deleting the year currently marked
    'current' to avoid leaving the school with no active year by accident.
    """
    year = get_object_or_404(AcademicYear, id=year_id)
 
    if year.is_current:
        messages.error(
            request,
            f"'{year.name}' is marked as the current academic year and can't be "
            "deleted. Mark a different year as current first."
        )
        return redirect("academic_year_list")
 
    name = year.name
    year.delete()
    messages.success(request, f"Academic year '{name}' deleted.")
    return redirect("academic_year_list")

@role_required('admin')
def academic_year_edit(request, pk):
    """
    Edit an existing academic year.
    """
    year = get_object_or_404(AcademicYear, pk=pk)

    if request.method == 'POST':
        form = AcademicYearForm(request.POST, instance=year)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Academic year '{year.name}' updated successfully.")
                return redirect('academic_year_list')
            except Exception as exc:
                messages.error(request, f"Error updating year: {exc}")
        else:
            messages.error(request, "Please fix the errors highlighted below.")
    else:
        form = AcademicYearForm(instance=year)

    # Reuse the same template; pass editing_year and the list
    context = {
        'form': form,
        'academic_years': AcademicYear.objects.all(),
        'editing_year': year,
        'active_page': 'academic_years',
    }
    return render(request, 'academics/academic_year_list.html', context)

# ---------------------------------------------------------------------------
# 2. Levels
# ---------------------------------------------------------------------------

@role_required('admin')
def level_list(request):
    """
    List all levels and create a new level with ordering and configuration options (Create & Read).
    """
    if request.method == "POST":
        form = LevelForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Level '{obj.name}' created successfully.")
                return redirect("level_list")
            except Exception as exc:
                messages.error(request, f"Error creating level: {exc}")
        else:
            messages.error(request, "Please fix the errors in the level creation form.")
    else:
        form = LevelForm()

    context = {
        "form": form,
        "levels": Level.objects.all().order_by("order"),
        "editing_level": None,
        "active_page": "levels",
    }
    return render(request, "academics/level_list.html", context)


@role_required('admin')
def level_edit(request, pk):
    """
    Update an existing academic level (Update).
    """
    level_obj = get_object_or_404(Level, pk=pk)

    if request.method == "POST":
        form = LevelForm(request.POST, instance=level_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Level '{level_obj.name}' updated successfully.")
                return redirect("level_list")
            except Exception as exc:
                messages.error(request, f"Error updating level: {exc}")
        else:
            messages.error(request, "Please fix the errors in the level update form.")
    else:
        form = LevelForm(instance=level_obj)

    context = {
        "form": form,
        "levels": Level.objects.all().order_by("order"),
        "editing_level": level_obj,
        "active_page": "levels",
    }
    return render(request, "academics/level_list.html", context)

# ---------------------------------------------------------------------------
# 3. Classes
# ---------------------------------------------------------------------------

@role_required('admin')
def class_list(request):
    """
    List all classes and create a new class (Create & Read).
    """
    if request.method == "POST":
        form = SchoolClassForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Class '{obj.name}' created successfully.")
                return redirect("class_list")
            except Exception as exc:
                messages.error(request, f"Error creating class: {exc}")
        else:
            messages.error(request, "Please fix errors in the class creation form.")
    else:
        form = SchoolClassForm()

    context = {
        "form": form,
        "classes": SchoolClass.objects.select_related('level').order_by('level__order', 'order'),
        "editing_class": None,
        "active_page": "classes",
    }
    return render(request, "academics/class_list.html", context)


@role_required('admin')
def class_edit(request, pk):
    """
    Update an existing class (Update).
    """
    cls_obj = get_object_or_404(SchoolClass, pk=pk)

    if request.method == "POST":
        form = SchoolClassForm(request.POST, instance=cls_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Class '{cls_obj.name}' updated successfully.")
                return redirect("class_list")
            except Exception as exc:
                messages.error(request, f"Error updating class: {exc}")
        else:
            messages.error(request, "Please fix errors in the class update form.")
    else:
        form = SchoolClassForm(instance=cls_obj)

    context = {
        "form": form,
        "classes": SchoolClass.objects.select_related('level').order_by('level__order', 'order'),
        "editing_class": cls_obj,
        "active_page": "classes",
    }
    return render(request, "academics/class_list.html", context)


# ---------------------------------------------------------------------------
# 4. Sections
# ---------------------------------------------------------------------------

@role_required('admin')
def section_list(request):
    """
    List all sections and create a new section (Create & Read).
    """
    if request.method == "POST":
        form = SectionForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Section '{obj.name}' for {obj.school_class} created successfully.")
                return redirect("section_list")
            except Exception as exc:
                messages.error(request, f"Error creating section: {exc}")
        else:
            messages.error(request, "Please fix errors in the section creation form.")
    else:
        form = SectionForm()

    context = {
        "form": form,
        "sections": Section.objects.select_related('school_class', 'school_class__level').order_by('school_class__level__order', 'school_class__order', 'name'),
        "editing_section": None,
        "active_page": "sections",
    }
    return render(request, "academics/section_list.html", context)


@role_required('admin')
def section_edit(request, pk):
    """
    Update an existing section (Update).
    """
    sec_obj = get_object_or_404(Section, pk=pk)

    if request.method == "POST":
        form = SectionForm(request.POST, instance=sec_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Section '{sec_obj.name}' updated successfully.")
                return redirect("section_list")
            except Exception as exc:
                messages.error(request, f"Error updating section: {exc}")
        else:
            messages.error(request, "Please fix errors in the section update form.")
    else:
        form = SectionForm(instance=sec_obj)

    context = {
        "form": form,
        "sections": Section.objects.select_related('school_class', 'school_class__level').order_by('school_class__level__order', 'school_class__order', 'name'),
        "editing_section": sec_obj,
        "active_page": "sections",
    }
    return render(request, "academics/section_list.html", context)


# ---------------------------------------------------------------------------
# 5. Faculties
# ---------------------------------------------------------------------------

@role_required('admin')
def faculty_list(request):
    """
    List all faculties and create a new faculty (Create & Read).
    """
    if request.method == "POST":
        form = FacultyForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Faculty '{obj.name}' created successfully.")
                return redirect("faculty_list")
            except Exception as exc:
                messages.error(request, f"Error creating faculty: {exc}")
        else:
            messages.error(request, "Please fix errors in the faculty form.")
    else:
        form = FacultyForm()

    context = {
        "form": form,
        "faculties": Faculty.objects.select_related('level').order_by('level__order', 'name'),
        "editing_faculty": None,
        "active_page": "faculties",
    }
    return render(request, "academics/faculty_list.html", context)


@role_required('admin')
def faculty_edit(request, pk):
    """
    Update an existing faculty stream (Update).
    """
    fac_obj = get_object_or_404(Faculty, pk=pk)

    if request.method == "POST":
        form = FacultyForm(request.POST, instance=fac_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Faculty '{fac_obj.name}' updated successfully.")
                return redirect("faculty_list")
            except Exception as exc:
                messages.error(request, f"Error updating faculty: {exc}")
        else:
            messages.error(request, "Please fix errors in the faculty form.")
    else:
        form = FacultyForm(instance=fac_obj)

    context = {
        "form": form,
        "faculties": Faculty.objects.select_related('level').order_by('level__order', 'name'),
        "editing_faculty": fac_obj,
        "active_page": "faculties",
    }
    return render(request, "academics/faculty_list.html", context)


# ---------------------------------------------------------------------------
# 6. Shifts
# ---------------------------------------------------------------------------

@role_required('admin')
def shift_list(request):
    """
    List all shifts and create a new shift (Create & Read).
    """
    if request.method == "POST":
        form = ShiftForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Shift '{obj.name}' created successfully.")
                return redirect("shift_list")
            except Exception as exc:
                messages.error(request, f"Error creating shift: {exc}")
        else:
            messages.error(request, "Please fix errors in the shift form.")
    else:
        form = ShiftForm()

    context = {
        "form": form,
        "shifts": Shift.objects.all().order_by('start_time', 'name'),
        "editing_shift": None,
        "active_page": "shifts",
    }
    return render(request, "academics/shift_list.html", context)


@role_required('admin')
def shift_edit(request, pk):
    """
    Update an existing shift (Update).
    """
    shift_obj = get_object_or_404(Shift, pk=pk)

    if request.method == "POST":
        form = ShiftForm(request.POST, instance=shift_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Shift '{shift_obj.name}' updated successfully.")
                return redirect("shift_list")
            except Exception as exc:
                messages.error(request, f"Error updating shift: {exc}")
        else:
            messages.error(request, "Please fix errors in the shift form.")
    else:
        form = ShiftForm(instance=shift_obj)

    context = {
        "form": form,
        "shifts": Shift.objects.all().order_by('start_time', 'name'),
        "editing_shift": shift_obj,
        "active_page": "shifts",
    }
    return render(request, "academics/shift_list.html", context)


# ---------------------------------------------------------------------------
# 7. Subjects
# ---------------------------------------------------------------------------

@role_required('admin')
def subject_list(request):
    """
    List all subjects and create a new subject (Create & Read).
    """
    if request.method == "POST":
        form = SubjectForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Subject '{obj.name}' created successfully.")
                return redirect("subject_list")
            except Exception as exc:
                messages.error(request, f"Error creating subject: {exc}")
        else:
            messages.error(request, "Please fix errors in the subject form.")
    else:
        form = SubjectForm()

    context = {
        "form": form,
        "subjects": Subject.objects.select_related('level').order_by('level__order', 'name'),
        "editing_subject": None,
        "active_page": "subjects",
    }
    return render(request, "academics/subject_list.html", context)


@role_required('admin')
def subject_edit(request, pk):
    """
    Update an existing subject (Update).
    """
    subj_obj = get_object_or_404(Subject, pk=pk)

    if request.method == "POST":
        form = SubjectForm(request.POST, instance=subj_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Subject '{subj_obj.name}' updated successfully.")
                return redirect("subject_list")
            except Exception as exc:
                messages.error(request, f"Error updating subject: {exc}")
        else:
            messages.error(request, "Please fix errors in the subject form.")
    else:
        form = SubjectForm(instance=subj_obj)

    context = {
        "form": form,
        "subjects": Subject.objects.select_related('level').order_by('level__order', 'name'),
        "editing_subject": subj_obj,
        "active_page": "subjects",
    }
    return render(request, "academics/subject_list.html", context)


# ---------------------------------------------------------------------------
# 8. Subject-Class Mapping
# ---------------------------------------------------------------------------

@role_required('admin')
def subject_class_mapping_list(request):
    """
    List all subject-class mappings and create a new mapping (Create & Read).
    """
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    if request.method == "POST":
        form = SubjectClassMappingForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Mapped '{obj.subject.name}' to Class {obj.school_class.name} successfully.")
                return redirect("subject_class_mapping_list")
            except Exception as exc:
                messages.error(request, f"Error creating mapping: {exc}")
        else:
            messages.error(request, "Please fix errors in the mapping form.")
    else:
        initial = {}
        if active_year:
            initial['academic_year'] = active_year
        form = SubjectClassMappingForm(initial=initial)

    context = {
        "form": form,
        "mappings": SubjectClassMapping.objects.select_related(
            'academic_year', 'school_class', 'subject', 'school_class__level'
        ).order_by('-academic_year__start_date', 'school_class__order', 'subject__name'),
        "editing_mapping": None,
        "active_page": "subject_class_mapping",
    }
    return render(request, "academics/subject_class_mapping_list.html", context)


@role_required('admin')
def subject_class_mapping_edit(request, pk):
    """
    Update an existing subject-class mapping (Update).
    """
    mapping_obj = get_object_or_404(SubjectClassMapping, pk=pk)

    if request.method == "POST":
        form = SubjectClassMappingForm(request.POST, instance=mapping_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Updated mapping for '{mapping_obj.subject.name}' on Class {mapping_obj.school_class.name}.")
                return redirect("subject_class_mapping_list")
            except Exception as exc:
                messages.error(request, f"Error updating mapping: {exc}")
        else:
            messages.error(request, "Please fix errors in the mapping form.")
    else:
        form = SubjectClassMappingForm(instance=mapping_obj)

    context = {
        "form": form,
        "mappings": SubjectClassMapping.objects.select_related(
            'academic_year', 'school_class', 'subject', 'school_class__level'
        ).order_by('-academic_year__start_date', 'school_class__order', 'subject__name'),
        "editing_mapping": mapping_obj,
        "active_page": "subject_class_mapping",
    }
    return render(request, "academics/subject_class_mapping_list.html", context)


# ---------------------------------------------------------------------------
# 9. Teacher Subject Assignment
# ---------------------------------------------------------------------------

@role_required('admin')
def teacher_subject_assignment_list(request):
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    qs = TeacherSubjectAssignment.objects.select_related(
        'teacher', 'subject', 'school_class', 'section', 'academic_year', 'teacher__user'
    ).order_by('-academic_year__start_date', 'school_class__order', 'teacher__user__first_name')

    year_id = request.GET.get('academic_year')
    class_id = request.GET.get('school_class')

    if year_id:
        qs = qs.filter(academic_year_id=year_id)
    if class_id:
        qs = qs.filter(school_class_id=class_id)

    if request.method == 'POST':
        form = TeacherSubjectAssignmentForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Successfully assigned '{obj.teacher}' to teach {obj.subject.name} for Class {obj.school_class.name}.")
                return redirect(request.path)
            except Exception as exc:
                messages.error(request, f"Error saving assignment: {exc}")
        else:
            messages.error(request, "Please check the form inputs for errors.")
    else:
        initial = {}
        if active_year:
            initial['academic_year'] = active_year
        form = TeacherSubjectAssignmentForm(initial=initial)

    context = {
        'form': form,
        'assignments': qs,
        'editing_assignment': None,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'selected_year': int(year_id) if year_id and year_id.isdigit() else None,
        'selected_class': int(class_id) if class_id and class_id.isdigit() else None,
        'active_page': 'teacher_subject_assignment',
    }
    return render(request, 'academics/teacher_subject_assignment_list.html', context)


@role_required('admin')
def teacher_subject_assignment_edit(request, pk):
    """
    Update an existing teacher subject assignment (Update).
    """
    assign_obj = get_object_or_404(TeacherSubjectAssignment, pk=pk)

    if request.method == "POST":
        form = TeacherSubjectAssignmentForm(request.POST, instance=assign_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Updated teacher assignment for {assign_obj.subject.name}.")
                return redirect("teacher_subject_assignment_list")
            except Exception as exc:
                messages.error(request, f"Error updating assignment: {exc}")
        else:
            messages.error(request, "Please fix errors in the assignment form.")
    else:
        form = TeacherSubjectAssignmentForm(instance=assign_obj)

    qs = TeacherSubjectAssignment.objects.select_related(
        'teacher', 'subject', 'school_class', 'section', 'academic_year', 'teacher__user'
    ).order_by('-academic_year__start_date', 'school_class__order', 'teacher__user__first_name')

    context = {
        'form': form,
        'assignments': qs,
        'editing_assignment': assign_obj,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'active_page': 'teacher_subject_assignment',
    }
    return render(request, 'academics/teacher_subject_assignment_list.html', context)


# ---------------------------------------------------------------------------
# 10. Assigned Class Teacher
# ---------------------------------------------------------------------------

@role_required('admin')
def assigned_class_teacher_list(request):
    """
    List all class teacher assignments and create a new assignment.
    """
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    qs = ClassTeacherAssignment.objects.select_related(
        'teacher', 'teacher__user', 'school_class', 'section', 'academic_year'
    ).order_by('-academic_year__start_date', 'school_class__order', 'section__name')

    year_id = request.GET.get('academic_year')
    class_id = request.GET.get('school_class')

    if year_id:
        qs = qs.filter(academic_year_id=year_id)
    if class_id:
        qs = qs.filter(school_class_id=class_id)

    if request.method == 'POST':
        form = ClassTeacherAssignmentForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Successfully assigned '{obj.teacher}' as Class Teacher for {obj.school_class} {obj.section.name}.")
                return redirect(request.path)
            except Exception as exc:
                messages.error(request, f"Error saving assignment: {exc}")
        else:
            messages.error(request, "Please check the form inputs for errors.")
    else:
        initial = {}
        if active_year:
            initial['academic_year'] = active_year
        form = ClassTeacherAssignmentForm(initial=initial)

    context = {
        'form': form,
        'assignments': qs,
        'editing_assignment': None,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'selected_year': int(year_id) if year_id and year_id.isdigit() else None,
        'selected_class': int(class_id) if class_id and class_id.isdigit() else None,
        'active_page': 'assigned_class_teacher',
    }
    return render(request, 'academics/assigned_class_teacher.html', context)


@role_required('admin')
def assigned_class_teacher_edit(request, pk):
    """
    Update an existing class teacher assignment.
    """
    assign_obj = get_object_or_404(ClassTeacherAssignment, pk=pk)

    if request.method == "POST":
        form = ClassTeacherAssignmentForm(request.POST, instance=assign_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f"Updated Class Teacher assignment for {assign_obj.school_class} {assign_obj.section.name}.")
                return redirect("assigned_class_teacher")
            except Exception as exc:
                messages.error(request, f"Error updating assignment: {exc}")
        else:
            messages.error(request, "Please fix errors in the assignment form.")
    else:
        form = ClassTeacherAssignmentForm(instance=assign_obj)

    qs = ClassTeacherAssignment.objects.select_related(
        'teacher', 'teacher__user', 'school_class', 'section', 'academic_year'
    ).order_by('-academic_year__start_date', 'school_class__order', 'section__name')

    context = {
        'form': form,
        'assignments': qs,
        'editing_assignment': assign_obj,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'active_page': 'assigned_class_teacher',
    }
    return render(request, 'academics/assigned_class_teacher.html', context)


# ---------------------------------------------------------------------------
# 11. Class Timetable
# ---------------------------------------------------------------------------

@role_required('admin', 'teacher')
def class_timetable_list(request):
    """
    List class timetables and create a new timetable slot.
    """
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    qs = ClassTimetable.objects.select_related(
        'academic_year', 'school_class', 'section', 'subject', 'teacher', 'teacher__user'
    ).order_by('day_of_week', 'start_time')

    year_id = request.GET.get('academic_year')
    class_id = request.GET.get('school_class')
    section_id = request.GET.get('section')
    day = request.GET.get('day_of_week')

    if year_id:
        qs = qs.filter(academic_year_id=year_id)
    elif active_year:
        qs = qs.filter(academic_year=active_year)

    if class_id:
        qs = qs.filter(school_class_id=class_id)
    if section_id:
        qs = qs.filter(section_id=section_id)
    if day:
        qs = qs.filter(day_of_week=day)

    if request.method == 'POST':
        form = ClassTimetableForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Timetable slot added for Class {obj.school_class.name} - {obj.subject.name}.")
                return redirect(request.path)
            except Exception as exc:
                messages.error(request, f"Error saving timetable slot: {exc}")
        else:
            messages.error(request, "Please check the form inputs for errors.")
    else:
        initial = {}
        if active_year:
            initial['academic_year'] = active_year
        if class_id:
            initial['school_class'] = class_id
        if section_id:
            initial['section'] = section_id
        form = ClassTimetableForm(initial=initial)

    # Group timetable slots by day of week for weekly schedule grid display
    days_order = [
        ('sunday', 'Sunday'),
        ('monday', 'Monday'),
        ('tuesday', 'Tuesday'),
        ('wednesday', 'Wednesday'),
        ('thursday', 'Thursday'),
        ('friday', 'Friday'),
        ('saturday', 'Saturday'),
    ]
    slots_by_day = {d[0]: [] for d in days_order}
    for slot in qs:
        if slot.day_of_week in slots_by_day:
            slots_by_day[slot.day_of_week].append(slot)

    timetable_days = [
        {'code': code, 'name': name, 'slots': slots_by_day[code]}
        for code, name in days_order
    ]

    # Build routine matrix: distinct time periods (rows) x days of week (columns)
    distinct_slots = sorted(list({(s.start_time, s.end_time) for s in qs}), key=lambda x: x[0])
    routine_matrix = []
    for start, end in distinct_slots:
        row_days = []
        for code, name in days_order:
            slots_matching = [s for s in qs if s.day_of_week == code and s.start_time == start and s.end_time == end]
            row_days.append({
                'day_code': code,
                'day_name': name,
                'slots': slots_matching
            })
        routine_matrix.append({
            'start_time': start,
            'end_time': end,
            'days': row_days
        })

    context = {
        'form': form,
        'timetables': qs,
        'timetable_days': timetable_days,
        'routine_matrix': routine_matrix,
        'editing_timetable': None,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'sections': Section.objects.select_related('school_class').all(),
        'days_choices': ClassTimetable.DAY_CHOICES,
        'selected_year': int(year_id) if year_id and year_id.isdigit() else (active_year.id if active_year else None),
        'selected_class': int(class_id) if class_id and class_id.isdigit() else None,
        'selected_section': int(section_id) if section_id and section_id.isdigit() else None,
        'selected_day': day,
        'active_page': 'class_timetable',
    }
    return render(request, 'timetables/class_timetables.html', context)


@role_required('admin')
def class_timetable_edit(request, pk):
    """
    Update an existing timetable slot.
    """
    timetable_obj = get_object_or_404(ClassTimetable, pk=pk)

    if request.method == "POST":
        form = ClassTimetableForm(request.POST, instance=timetable_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Timetable slot updated successfully.")
                return redirect("class_timetable")
            except Exception as exc:
                messages.error(request, f"Error updating timetable slot: {exc}")
        else:
            messages.error(request, "Please fix errors in the timetable form.")
    else:
        form = ClassTimetableForm(instance=timetable_obj)

    qs = ClassTimetable.objects.select_related(
        'academic_year', 'school_class', 'section', 'subject', 'teacher', 'teacher__user'
    ).order_by('day_of_week', 'start_time')

    days_order = [
        ('sunday', 'Sunday'),
        ('monday', 'Monday'),
        ('tuesday', 'Tuesday'),
        ('wednesday', 'Wednesday'),
        ('thursday', 'Thursday'),
        ('friday', 'Friday'),
        ('saturday', 'Saturday'),
    ]
    slots_by_day = {d[0]: [] for d in days_order}
    for slot in qs:
        if slot.day_of_week in slots_by_day:
            slots_by_day[slot.day_of_week].append(slot)

    timetable_days = [
        {'code': code, 'name': name, 'slots': slots_by_day[code]}
        for code, name in days_order
    ]

    distinct_slots = sorted(list({(s.start_time, s.end_time) for s in qs}), key=lambda x: x[0])
    routine_matrix = []
    for start, end in distinct_slots:
        row_days = []
        for code, name in days_order:
            slots_matching = [s for s in qs if s.day_of_week == code and s.start_time == start and s.end_time == end]
            row_days.append({
                'day_code': code,
                'day_name': name,
                'slots': slots_matching
            })
        routine_matrix.append({
            'start_time': start,
            'end_time': end,
            'days': row_days
        })

    context = {
        'form': form,
        'timetables': qs,
        'timetable_days': timetable_days,
        'routine_matrix': routine_matrix,
        'editing_timetable': timetable_obj,
        'academic_years': AcademicYear.objects.all(),
        'school_classes': SchoolClass.objects.all(),
        'sections': Section.objects.select_related('school_class').all(),
        'days_choices': ClassTimetable.DAY_CHOICES,
        'active_page': 'class_timetable',
    }
    return render(request, 'timetables/class_timetables.html', context)


# ---------------------------------------------------------------------------
# 12. Exam Schedule
# ---------------------------------------------------------------------------

@role_required('admin', 'teacher')
def exam_schedule_list(request):
    """
    List exam schedules and create a new exam schedule entry.
    """
    qs = ExamSchedule.objects.select_related(
        'exam', 'exam__term', 'exam__term__academic_year', 'school_class', 'section', 'subject'
    ).order_by('exam_date', 'start_time')

    exam_id = request.GET.get('exam')
    class_id = request.GET.get('school_class')
    section_id = request.GET.get('section')

    if exam_id:
        qs = qs.filter(exam_id=exam_id)
    if class_id:
        qs = qs.filter(school_class_id=class_id)
    if section_id:
        qs = qs.filter(section_id=section_id)

    if request.method == 'POST':
        form = ExamScheduleForm(request.POST)
        if form.is_valid():
            try:
                obj = form.save()
                messages.success(request, f"Exam schedule entry added for {obj.subject.name} - Class {obj.school_class.name}.")
                return redirect(request.path)
            except Exception as exc:
                messages.error(request, f"Error saving exam schedule: {exc}")
        else:
            messages.error(request, "Please check the form inputs for errors.")
    else:
        initial = {}
        if exam_id:
            initial['exam'] = exam_id
        if class_id:
            initial['school_class'] = class_id
        if section_id:
            initial['section'] = section_id
        form = ExamScheduleForm(initial=initial)

    context = {
        'form': form,
        'schedules': qs,
        'editing_schedule': None,
        'exams': Exam.objects.select_related('term', 'term__academic_year').all(),
        'school_classes': SchoolClass.objects.all(),
        'sections': Section.objects.select_related('school_class').all(),
        'selected_exam': int(exam_id) if exam_id and exam_id.isdigit() else None,
        'selected_class': int(class_id) if class_id and class_id.isdigit() else None,
        'selected_section': int(section_id) if section_id and section_id.isdigit() else None,
        'active_page': 'exam_schedule',
    }
    return render(request, 'timetables/exam_schedule.html', context)


@role_required('admin')
def exam_schedule_edit(request, pk):
    """
    Update an existing exam schedule entry.
    """
    schedule_obj = get_object_or_404(ExamSchedule, pk=pk)

    if request.method == "POST":
        form = ExamScheduleForm(request.POST, instance=schedule_obj)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, "Exam schedule updated successfully.")
                return redirect("exam_schedule")
            except Exception as exc:
                messages.error(request, f"Error updating exam schedule: {exc}")
        else:
            messages.error(request, "Please fix errors in the form.")
    else:
        form = ExamScheduleForm(instance=schedule_obj)

    qs = ExamSchedule.objects.select_related(
        'exam', 'exam__term', 'exam__term__academic_year', 'school_class', 'section', 'subject'
    ).order_by('exam_date', 'start_time')

    context = {
        'form': form,
        'schedules': qs,
        'editing_schedule': schedule_obj,
        'exams': Exam.objects.select_related('term', 'term__academic_year').all(),
        'school_classes': SchoolClass.objects.all(),
        'sections': Section.objects.select_related('school_class').all(),
        'active_page': 'exam_schedule',
    }
    return render(request, 'timetables/exam_schedule.html', context)


# ---------------------------------------------------------------------------
# 13. Teacher Timetable
# ---------------------------------------------------------------------------

@role_required('admin', 'teacher')
def teacher_timetable(request):
    """
    Display weekly timetable for a selected teacher.
    """
    active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    teachers = Teacher.objects.select_related('user').all()
    selected_teacher_id = request.GET.get('teacher')
    selected_year_id = request.GET.get('academic_year')

    selected_teacher = None
    if selected_teacher_id and selected_teacher_id.isdigit():
        selected_teacher = teachers.filter(id=selected_teacher_id).first()

    # If logged in as teacher and no explicit selection made, default to current teacher
    if not selected_teacher and hasattr(request.user, 'teacher_profile'):
        selected_teacher = request.user.teacher_profile

    # Fallback to first available teacher
    if not selected_teacher and teachers.exists():
        selected_teacher = teachers.first()

    qs = ClassTimetable.objects.none()
    if selected_teacher:
        qs = ClassTimetable.objects.filter(teacher=selected_teacher).select_related(
            'academic_year', 'school_class', 'section', 'subject'
        ).order_by('day_of_week', 'start_time')

        if selected_year_id and selected_year_id.isdigit():
            qs = qs.filter(academic_year_id=selected_year_id)
        elif active_year:
            qs = qs.filter(academic_year=active_year)

    days_order = [
        ('sunday', 'Sunday'),
        ('monday', 'Monday'),
        ('tuesday', 'Tuesday'),
        ('wednesday', 'Wednesday'),
        ('thursday', 'Thursday'),
        ('friday', 'Friday'),
        ('saturday', 'Saturday'),
    ]
    slots_by_day = {d[0]: [] for d in days_order}
    for slot in qs:
        if slot.day_of_week in slots_by_day:
            slots_by_day[slot.day_of_week].append(slot)

    timetable_days = [
        {'code': code, 'name': name, 'slots': slots_by_day[code]}
        for code, name in days_order
    ]

    context = {
        'teachers': teachers,
        'selected_teacher': selected_teacher,
        'academic_years': AcademicYear.objects.all(),
        'selected_year': int(selected_year_id) if selected_year_id and selected_year_id.isdigit() else (active_year.id if active_year else None),
        'timetable_days': timetable_days,
        'timetables': qs,
        'active_page': 'teacher_timetable',
    }
    return render(request, 'timetables/teacher_timetables.html', context)


# ---------------------------------------------------------------------------
# Shared delete view (used by all tables' row "Delete" buttons)
# ---------------------------------------------------------------------------

_DELETABLE_MODELS = {
    'academic-year': AcademicYear,
    'level': Level,
    'class': SchoolClass,
    'section': Section,
    'faculty': Faculty,
    'shift': Shift,
    'subject': Subject,
    'subject-class-mapping': SubjectClassMapping,
    'teacher-subject-assignment': TeacherSubjectAssignment,
    'class-teacher-assignment': ClassTeacherAssignment,
    'class-timetable': ClassTimetable,
    'exam-schedule': ExamSchedule,
}


@role_required('admin')
def academics_delete(request, slug, pk):
    """
    Generic delete endpoint for any Academic Structure record, e.g.:
        POST /academics/level/7/delete/
    `slug` must be one of the keys in _DELETABLE_MODELS (kept to a fixed
    whitelist so this can't be used to delete arbitrary models).
    """
    model = _DELETABLE_MODELS.get(slug)
    if model is None:
        messages.error(request, "Unknown item type.")
        return redirect('admin_dashboard')

    obj = get_object_or_404(model, pk=pk)

    if request.method == 'POST':
        label = str(obj)
        try:
            obj.delete()
            messages.success(request, f"Deleted '{label}'.")
        except Exception as exc:
            messages.error(
                request,
                f"Could not delete '{label}' — it's likely still referenced "
                f"elsewhere (e.g. a class still has sections). ({exc})"
            )

    next_url = request.META.get('HTTP_REFERER')
    return redirect(next_url or 'admin_dashboard')


EXAM_TERMINAL_CHOICES = [
    ("first", "First Terminal"),
    ("second", "Second Terminal"),
    ("third", "Third Terminal"),
    ("final", "Final Terminal"),
]

# ============================================================
# TEACHER MARKS ENTRY PAGE
# ============================================================

@role_required("teacher")
def teacher_marks_entry(request):
    """
    Teacher Marks Entry Page.

    Teacher selects:

        Academic Year
        Level
        Class
        Section
        Subject
        Exam Terminal

    Students are loaded through teacher_marks_load().
    """

    # ========================================================
    # ACTIVE ACADEMIC YEARS ONLY
    # ========================================================

    academic_years = (
        AcademicYear.objects
        .filter(status="active")
        .order_by("-start_date")
    )

 # ========================================================
    # LEVELS
    # ========================================================

    levels = (
        Level.objects
        .order_by(
            "order",
            "name",
        )
    )

    # ========================================================
    # CLASSES
    # ========================================================

    classes = (
        SchoolClass.objects
        .select_related("level")
        .order_by(
            "level__order",
            "order",
            "name",
        )
    )

    # ========================================================
    # SECTIONS
    # ========================================================

    sections = (
        Section.objects
        .select_related(
            "school_class",
            "school_class__level",
        )
        .order_by(
            "school_class__level__order",
            "school_class__order",
            "name",
        )
    )

    # ========================================================
    # SUBJECTS
    # ========================================================

    subjects = (
        Subject.objects
        .filter(status="active")
        .select_related("level")
        .order_by(
            "level__order",
            "name",
        )
    )

    # ========================================================
    # CURRENT ACADEMIC YEAR
    # ========================================================

    current_academic_year = (
        academic_years
        .filter(is_current=True)
        .first()
    )

    # Fallback to first active year
    if not current_academic_year:
        current_academic_year = academic_years.first()

    # ========================================================
    # CONTEXT
    # ========================================================

    context = {
        "academic_years": academic_years,

        "levels": levels,

        "classes": classes,

        "sections": sections,

        "subjects": subjects,

        "exam_terminals": EXAM_TERMINAL_CHOICES,

        "current_academic_year": current_academic_year,

        "active_page": "marks_entry",

        "page_title": "Enter Student Marks",
    }

    return render(
        request,
        "teachers/teacher_marks_entry.html",
        context,
    )
# ============================================================
# LOAD STUDENTS
# ============================================================
 
@role_required("teacher")
@require_GET
def teacher_marks_load(request):
    """
    AJAX endpoint for loading students.
 
    Filters:
        Academic Year
        Level
        Class
        Section
        Subject
        Exam Terminal
 
    Returns JSON only.
    """
 
    try:
 
        # ====================================================
        # GET PARAMETERS
        # ====================================================
 
        academic_year_id = request.GET.get("academic_year")
        level_id = request.GET.get("level")
        class_id = request.GET.get("school_class")
        section_id = request.GET.get("section")
        subject_id = request.GET.get("subject")
        terminal = request.GET.get("exam_terminal")
 
        # ====================================================
        # BASIC VALIDATION
        # ====================================================
 
        if not academic_year_id:
            return JsonResponse({
                "success": False,
                "message": "Academic year is required.",
            }, status=400)
 
        if not level_id:
            return JsonResponse({
                "success": False,
                "message": "Level is required.",
            }, status=400)
 
        if not class_id:
            return JsonResponse({
                "success": False,
                "message": "Class is required.",
            }, status=400)
 
        if not section_id:
            return JsonResponse({
                "success": False,
                "message": "Section is required.",
            }, status=400)
 
        if not subject_id:
            return JsonResponse({
                "success": False,
                "message": "Subject is required.",
            }, status=400)
 
        if not terminal:
            return JsonResponse({
                "success": False,
                "message": "Exam terminal is required.",
            }, status=400)
 
        # ====================================================
        # TERMINAL VALIDATION
        # ====================================================
 
        terminal_choices = dict(EXAM_TERMINAL_CHOICES)
 
        if terminal not in terminal_choices:
            return JsonResponse({
                "success": False,
                "message": "Invalid exam terminal.",
            }, status=400)
 
        # ====================================================
        # GET OBJECTS (each raises Http404 -> caught below as 500
        # unless you convert to a clean 404 JSON response instead)
        # ====================================================
 
        try:
            academic_year = AcademicYear.objects.get(pk=academic_year_id)
            level = Level.objects.get(pk=level_id)
            school_class = SchoolClass.objects.get(pk=class_id)
            section = Section.objects.get(pk=section_id)
            subject = Subject.objects.get(pk=subject_id)
        except (
            AcademicYear.DoesNotExist,
            Level.DoesNotExist,
            SchoolClass.DoesNotExist,
            Section.DoesNotExist,
            Subject.DoesNotExist,
        ):
            return JsonResponse({
                "success": False,
                "message": (
                    "One of the selected filters no longer exists. "
                    "Please refresh the page and try again."
                ),
            }, status=404)
 
        # ====================================================
        # LEVEL / CLASS VALIDATION
        # ====================================================
 
        if school_class.level_id != level.id:
            return JsonResponse({
                "success": False,
                "message": "Selected class does not belong to the selected level.",
            }, status=400)
 
        # ====================================================
        # SECTION / CLASS VALIDATION
        # ====================================================
 
        if section.school_class_id != school_class.id:
            return JsonResponse({
                "success": False,
                "message": "Selected section does not belong to the selected class.",
            }, status=400)
 
        # ====================================================
        # SUBJECT / LEVEL VALIDATION
        # ====================================================
 
        if subject.level_id != level.id:
            return JsonResponse({
                "success": False,
                "message": "Selected subject does not belong to the selected level.",
            }, status=400)
 
        # ====================================================
        # TEACHER PROFILE
        # ====================================================
        teacher = getattr(request.user, "teacher", None)

        if teacher is None:
            teacher = getattr(request.user, "teacher_profile", None)

        is_admin_user = request.user.is_superuser or getattr(request.user, "role", "") == "admin"

        if teacher is None and not is_admin_user:
            return JsonResponse({
                "success": False,
                "message": "Teacher profile was not found for the logged-in account.",
            }, status=403)

        # ====================================================
        # TEACHER SUBJECT ASSIGNMENT
        # ====================================================

        if teacher:
            assignment_filter = {
                "teacher": teacher,
                "academic_year": academic_year,
                "school_class": school_class,
                "subject": subject,
            }

            teacher_has_assignment = (
                TeacherSubjectAssignment.objects
                .filter(**assignment_filter, section=section)
                .exists()
                or
                TeacherSubjectAssignment.objects
                .filter(**assignment_filter, section__isnull=True)
                .exists()
            )

            if not teacher_has_assignment and not is_admin_user:
                return JsonResponse({
                    "success": False,
                    "message": (
                        "You are not assigned to teach this subject for the "
                        "selected class, section and academic year."
                    ),
                }, status=403)

        # ====================================================
        # STUDENTS
        # --------------------------------------------------
        # IMPORTANT FIX: the previous version filtered with
        # status="active" (exact match). If your DB actually
        # stores "Active", "ACTIVE", or similar, that filter
        # silently returns zero rows with no error at all —
        # it just looks like "no students load". We now match
        # case-insensitively against a small set of accepted
        # values. Adjust the list below to match your actual
        # Student.status choices.
        # ====================================================
 
        ACTIVE_STATUS_VALUES = ["active", "enrolled", "current"]
 
        active_status_q = Q()
        for value in ACTIVE_STATUS_VALUES:
            active_status_q |= Q(status__iexact=value)
 
        students = (
            Student.objects
            .filter(
                active_status_q,
                academic_year=academic_year,
                school_class=school_class,
                section=section,
            )
            .filter(
                Q(user__isnull=True) | Q(user__is_active=True)
            )
            .select_related(
                "user",
                "school_class",
                "section",
                "academic_year",
            )
            .order_by("roll_no", "student_id")
        )
 
        # ====================================================
        # EXISTING MARKS
        # ====================================================
 
        existing_marks = {
            mark.student_id: mark
            for mark in (
                MarkEntry.objects
                .filter(
                    academic_year=academic_year,
                    school_class=school_class,
                    section=section,
                    subject=subject,
                    exam_terminal=terminal,
                    student__in=students,
                )
            )
        }
 
        # ====================================================
        # SUBJECT META
        # ====================================================
 
        full_marks = Decimal(str(getattr(subject, "full_marks", 100) or 100))
        pass_marks = Decimal(str(getattr(subject, "pass_marks", 40) or 40))
        theory_full_marks = Decimal(str(getattr(subject, "theory_full_marks", 75) or 75))
        practical_full_marks = Decimal(str(getattr(subject, "practical_full_marks", 25) or 25))
        has_practical = bool(getattr(subject, "has_practical", True))
 
        subject_meta = {
            "id": subject.id,
            "name": subject.name,
            "code": getattr(subject, "code", ""),
            "full_marks": float(full_marks),
            "pass_marks": float(pass_marks),
            "has_practical": has_practical,
            "theory_full_marks": float(theory_full_marks),
            "practical_full_marks": float(practical_full_marks),
        }
 
        # ====================================================
        # STUDENT JSON DATA
        # ====================================================
 
        student_data = []
 
        for student in students:
 
            mark = existing_marks.get(student.id)
 
            # ------------------------------------------------
            # NAME
            # ------------------------------------------------
 
            full_name = ""
 
            if getattr(student, "user", None):
                full_name = student.user.get_full_name()
 
                if not full_name:
                    full_name = (
                        f"{student.user.first_name} {student.user.last_name}"
                    ).strip()
 
                if not full_name:
                    full_name = student.user.username
 
            if not full_name:
                full_name = str(student)
 
            # ------------------------------------------------
            # EXISTING MARK
            # ------------------------------------------------
 
            if mark:
                theory = mark.theory_marks or Decimal("0.00")
                practical = mark.practical_marks or Decimal("0.00")
                total = mark.total_marks or Decimal("0.00")
                percentage = mark.percentage or Decimal("0.00")
                grade = mark.grade or ""
                gpa = min(mark.gpa or Decimal("0.00"), Decimal("4.00"))
                remarks = mark.remarks or ""
                status = mark.status or "draft"
            else:
                theory = Decimal("0.00")
                practical = Decimal("0.00")
                total = Decimal("0.00")
                percentage = Decimal("0.00")
                grade = ""
                gpa = Decimal("0.00")
                remarks = ""
                status = "draft"
 
            # ------------------------------------------------
            # DATA
            # ------------------------------------------------
 
            student_data.append({
                "student_id": student.id,
                "mark_id": mark.id if mark else None,
                "student_code": getattr(student, "student_id", ""),
                "roll_no": getattr(student, "roll_no", ""),
                "full_name": full_name,
                "theory_marks": float(theory),
                "practical_marks": float(practical),
                "total_marks": float(total),
                "percentage": float(percentage),
                "grade": grade,
                "gpa": float(gpa),
                "remarks": remarks,
                "status": status,
            })
 
        # ====================================================
        # SUCCESS RESPONSE
        # ====================================================
 
        return JsonResponse({
            "success": True,
            "count": len(student_data),
            "students": student_data,
            "subject_meta": subject_meta,
            "terminal": terminal,
            "terminal_label": terminal_choices[terminal],
            "has_existing_marks": bool(existing_marks),
        })
 
    # ========================================================
    # EXPECTED VALIDATION ERROR
    # ========================================================
 
    except ValueError as exc:
        return JsonResponse({
            "success": False,
            "message": str(exc),
        }, status=400)
 
    # ========================================================
    # UNEXPECTED ERROR
    # ========================================================
 
    except Exception as exc:
 
        import traceback
        traceback.print_exc()
 
        return JsonResponse({
            "success": False,
            "message": f"Unable to load students. Server error: {str(exc)}",
        }, status=500)

# ============================================================
# SAVE MARKS
# ============================================================

@role_required("teacher")
@require_POST
def teacher_marks_save(request):

    try:

        data = json.loads(
            request.body
        )

    except (
        json.JSONDecodeError,
        TypeError,
    ):

        return JsonResponse({
            "success": False,
            "message": "Invalid request data.",
        }, status=400)

    # ========================================================
    # FILTERS
    # ========================================================

    academic_year_id = data.get(
        "academic_year"
    )

    class_id = data.get(
        "school_class"
    )

    section_id = data.get(
        "section"
    )

    subject_id = data.get(
        "subject"
    )

    terminal = data.get(
        "exam_terminal"
    )

    students_data = data.get(
        "students",
        []
    )

    status = data.get(
        "status",
        "draft",
    )

    # ========================================================
    # VALIDATE
    # ========================================================

    if status not in [
        "draft",
        "submitted",
        "verified",
        "published",
    ]:
        return JsonResponse({
            "success": False,
            "message": "Invalid marks status.",
        }, status=400)

    is_admin = request.user.is_superuser or getattr(request.user, "role", "") == "admin"
    if status == "published" and not is_admin:
        return JsonResponse({
            "success": False,
            "message": "Only school administrators can publish examination results.",
        }, status=403)

    if not all([
        academic_year_id,
        class_id,
        section_id,
        subject_id,
        terminal,
    ]):

        return JsonResponse({
            "success": False,
            "message": (
                "Academic year, class, section, "
                "subject and exam terminal are required."
            ),
        }, status=400)

    if terminal not in dict(EXAM_TERMINAL_CHOICES):

        return JsonResponse({
            "success": False,
            "message": "Invalid exam terminal.",
        }, status=400)

    # ========================================================
    # OBJECTS
    # ========================================================

    academic_year = get_object_or_404(
        AcademicYear,
        pk=academic_year_id,
    )

    school_class = get_object_or_404(
        SchoolClass,
        pk=class_id,
    )

    section = get_object_or_404(
        Section,
        pk=section_id,
    )

    subject = get_object_or_404(
        Subject,
        pk=subject_id,
    )

    # ========================================================
    # VALIDATE SECTION
    # ========================================================

    if section.school_class_id != school_class.id:

        return JsonResponse({
            "success": False,
            "message": "Invalid section for selected class.",
        }, status=400)

    # ========================================================
    # TEACHER
    # ========================================================

    teacher = getattr(
        request.user,
        "teacher",
        None,
    )

    if not teacher:

        teacher = getattr(
            request.user,
            "teacher_profile",
            None,
        )

    is_admin_user = request.user.is_superuser or getattr(request.user, "role", "") == "admin"

    if not teacher and not is_admin_user:

        return JsonResponse({
            "success": False,
            "message": "Teacher profile was not found.",
        }, status=403)

    # ========================================================
    # ASSIGNMENT CHECK
    # ========================================================

    if teacher:

        assignment_filter = {
            "teacher": teacher,
            "academic_year": academic_year,
            "school_class": school_class,
            "subject": subject,
        }

        allowed = (
            TeacherSubjectAssignment.objects
            .filter(
                **assignment_filter,
                section=section,
            )
            .exists()
            or
            TeacherSubjectAssignment.objects
            .filter(
                **assignment_filter,
                section__isnull=True,
            )
            .exists()
        )

        if not allowed and not is_admin_user:

            return JsonResponse({
                "success": False,
                "message": (
                    "You are not assigned to this subject/class/section."
                ),
            }, status=403)

    # ========================================================
    # EXAM OBJECT
    # ========================================================

    terminal_map = {
        "first": ("First Terminal Examination", "first_term"),
        "second": ("Second Terminal Examination", "second_term"),
        "third": ("Third Terminal Examination", "third_term"),
        "final": ("Final Examination", "final_exam"),
    }
    exam_name, exam_type = terminal_map.get(
        terminal,
        (f"{terminal.title()} Term Examination", "first_term")
    )

    exam, _ = Exam.objects.get_or_create(
        academic_year=academic_year,
        exam_type=exam_type,
        defaults={
            "name": exam_name,
            "start_date": academic_year.start_date,
            "end_date": academic_year.end_date,
        }
    )

    # ========================================================
    # SAVE OR UPDATE TRACKING
    # ========================================================

    existing_entries_count = MarkEntry.objects.filter(
        academic_year=academic_year,
        school_class=school_class,
        section=section,
        subject=subject,
        exam_terminal=terminal,
    ).count()

    is_update = existing_entries_count > 0

    saved_count = 0

    try:

        with transaction.atomic():

            for row in students_data:

                student_raw_id = row.get("student_id")

                if not student_raw_id:
                    continue

                student = None
                if isinstance(student_raw_id, int) or (isinstance(student_raw_id, str) and student_raw_id.isdigit()):
                    student = Student.objects.filter(pk=int(student_raw_id)).first()
                if not student:
                    student = Student.objects.filter(student_id=str(student_raw_id)).first()

                if not student:
                    continue

                # --------------------------------------------
                # PARSE THEORY & PRACTICAL
                # --------------------------------------------

                theory_raw = row.get("theory_marks")
                practical_raw = row.get("practical_marks")

                try:

                    theory = (
                        Decimal(str(theory_raw))
                        if theory_raw not in [
                            None,
                            "",
                            "null",
                            "undefined",
                        ]
                        else Decimal("0.00")
                    )

                    practical = (
                        Decimal(str(practical_raw))
                        if practical_raw not in [
                            None,
                            "",
                            "null",
                            "undefined",
                        ]
                        else Decimal("0.00")
                    )

                except (
                    InvalidOperation,
                    ValueError,
                    TypeError,
                ):

                    raise ValueError(
                        f"Invalid marks for student {student.student_id or student.id}."
                    )

                # --------------------------------------------
                # NEGATIVE CHECK
                # --------------------------------------------

                if theory < 0:

                    raise ValueError(
                        f"Theory marks cannot be negative for {student.student_id or student.id}."
                    )

                if practical < 0:

                    raise ValueError(
                        f"Practical marks cannot be negative for {student.student_id or student.id}."
                    )

                # --------------------------------------------
                # THEORY MAX (Default: 75)
                # --------------------------------------------

                theory_max = Decimal(
                    str(
                        subject.theory_full_marks
                        if (subject.theory_full_marks and subject.theory_full_marks > 0)
                        else 75
                    )
                )

                if theory > theory_max:

                    raise ValueError(
                        f"Theory marks for {student.student_id or student.id} cannot exceed {theory_max}."
                    )

                # --------------------------------------------
                # PRACTICAL MAX (Default: 25)
                # --------------------------------------------

                practical_max = Decimal(
                    str(
                        subject.practical_full_marks
                        if (subject.practical_full_marks and subject.practical_full_marks > 0)
                        else 25
                    )
                )

                if practical > practical_max:

                    raise ValueError(
                        f"Practical marks for {student.student_id or student.id} cannot exceed {practical_max}."
                    )

                # --------------------------------------------
                # TOTAL
                # --------------------------------------------

                total = (
                    theory + practical
                ).quantize(
                    Decimal("0.01")
                )

                # --------------------------------------------
                # PERCENTAGE
                # --------------------------------------------

                full_marks = Decimal(
                    str(
                        subject.full_marks or 100
                    )
                )

                if full_marks > 0:

                    percentage = (
                        total / full_marks
                    ) * Decimal("100")

                else:

                    percentage = Decimal("0.00")

                percentage = percentage.quantize(
                    Decimal("0.01")
                )

                # --------------------------------------------
                # GRADE + GPA
                # --------------------------------------------

                grade_result = calculate_grade_and_gpa(
                    percentage
                )

                grade = grade_result["grade"]

                gpa = min(
                    grade_result["gpa"],
                    Decimal("4.00"),
                )

                # --------------------------------------------
                # REMARK
                # --------------------------------------------

                remarks = (
                    row.get("remarks")
                    or ""
                ).strip()

                # --------------------------------------------
                # SAVE OR UPDATE ENTRY
                # --------------------------------------------

                defaults = {
                    "exam": exam,
                    "theory_marks": theory,
                    "practical_marks": practical,
                    "total_marks": total,
                    "percentage": percentage,
                    "grade": grade,
                    "gpa": gpa,
                    "remarks": remarks,
                    "entered_by": teacher,
                    "status": status,
                }

                mark_entry = MarkEntry.objects.filter(
                    student=student,
                    academic_year=academic_year,
                    school_class=school_class,
                    section=section,
                    subject=subject,
                    exam_terminal=terminal,
                ).first()

                if mark_entry:
                    for key, val in defaults.items():
                        setattr(mark_entry, key, val)
                    mark_entry.save()
                else:
                    MarkEntry.objects.create(
                        student=student,
                        academic_year=academic_year,
                        school_class=school_class,
                        section=section,
                        subject=subject,
                        exam_terminal=terminal,
                        **defaults
                    )

                saved_count += 1

    except ValueError as exc:

        return JsonResponse({
            "success": False,
            "message": str(exc),
        }, status=400)

    except Exception as exc:

        import traceback
        traceback.print_exc()

        return JsonResponse({
            "success": False,
            "message": (
                f"Unable to save marks: {str(exc)}"
            ),
        }, status=500)

    # ========================================================
    # RESPONSE
    # ========================================================

    action_msg = "Student marks updated successfully." if is_update else "Student marks saved successfully."
    action_type = "updated" if is_update else "created"

    return JsonResponse({
        "success": True,
        "action": action_type,
        "is_update": is_update,
        "message": action_msg,
        "saved_count": saved_count,
    })


@role_required("teacher")
@require_POST
def teacher_marks_delete(request, mark_id):
    """
    Delete a specific student mark entry.
    """
    mark = get_object_or_404(MarkEntry, pk=mark_id)

    teacher = getattr(request.user, "teacher", None) or getattr(request.user, "teacher_profile", None)
    is_admin_user = request.user.is_superuser or getattr(request.user, "role", "") == "admin"
    if not teacher and not is_admin_user:
        return JsonResponse({"success": False, "message": "Teacher profile not found."}, status=403)

    if teacher:
        assignment_filter = {
            "teacher": teacher,
            "academic_year": mark.academic_year,
            "school_class": mark.school_class,
            "subject": mark.subject,
        }
        allowed = (
            TeacherSubjectAssignment.objects.filter(**assignment_filter, section=mark.section).exists()
            or TeacherSubjectAssignment.objects.filter(**assignment_filter, section__isnull=True).exists()
        )
        if not allowed and not is_admin_user:
            return JsonResponse({"success": False, "message": "You are not authorized to delete this mark entry."}, status=403)

    if mark.status == "published":
        return JsonResponse({"success": False, "message": "Published mark entries cannot be deleted."}, status=400)

    mark.delete()
    return JsonResponse({
        "success": True,
        "message": "Student mark entry deleted successfully.",
        "mark_id": mark_id,
    })

# ============================================================
# PARSE MARK
# ============================================================

def parse_mark(value):
    """
    Safely convert submitted marks to Decimal.
    """

    if value in [
        None,
        "",
        "null",
        "undefined",
    ]:

        return None

    try:

        value = Decimal(
            str(value)
        )

    except (
        InvalidOperation,
        ValueError,
        TypeError,
    ):

        raise ValueError(
            f"Invalid marks value: {value}"
        )

    if value < 0:

        raise ValueError(
            "Marks cannot be negative."
        )

    return value


@role_required("admin", "teacher")
def marks_verify(request):
    """
    Teacher & Admin marks verification, auditing, and CRUD management view.
    - Teachers can verify and confirm marks (submitted status).
    - Only Admin can publish results (published status).
    """
    is_admin_user = request.user.is_superuser or getattr(request.user, "role", "") == "admin"

    # ========================================================
    # POST: HANDLE CRUD & BULK ACTIONS
    # ========================================================
    if request.method == "POST":
        action = request.POST.get("action")
        entry_ids = request.POST.getlist("entry_ids")
        single_entry_id = request.POST.get("entry_id")

        if single_entry_id and single_entry_id not in entry_ids:
            entry_ids.append(single_entry_id)

        if action == "delete":
            if entry_ids:
                deleted_count, _ = MarkEntry.objects.filter(id__in=entry_ids).delete()
                messages.success(request, f"{deleted_count} mark entry record(s) deleted successfully.")
            else:
                messages.warning(request, "No mark entry selected for deletion.")

        elif action in ["publish_all", "publish"]:
            if not is_admin_user:
                messages.error(request, "Permission denied. Only school administrators are authorized to publish examination results.")
            elif entry_ids:
                updated_count = MarkEntry.objects.filter(id__in=entry_ids).update(status="published")
                messages.success(request, f"{updated_count} mark entry record(s) published successfully. Result is now visible to students.")
            else:
                messages.warning(request, "No mark entries selected for publishing.")

        elif action in ["submit_all", "submit", "verify_all", "verify"]:
            if entry_ids:
                updated_count = MarkEntry.objects.filter(id__in=entry_ids).update(status="submitted")
                messages.success(request, f"{updated_count} mark entry record(s) verified and confirmed by teacher.")
            else:
                messages.warning(request, "No mark entries selected to verify.")

        elif action in ["draft_all", "draft"]:
            if entry_ids:
                updated_count = MarkEntry.objects.filter(id__in=entry_ids).update(status="draft")
                messages.success(request, f"{updated_count} mark entry record(s) returned to draft status.")
            else:
                messages.warning(request, "No mark entries selected to revert to draft.")

        elif action == "update_single":
            mark_id = request.POST.get("mark_id")
            if mark_id:
                mark_entry = MarkEntry.objects.filter(id=mark_id).first()
                if mark_entry:
                    try:
                        theory_raw = request.POST.get("theory_marks", "0")
                        practical_raw = request.POST.get("practical_marks", "0")
                        remarks = request.POST.get("remarks", "").strip()

                        theory = Decimal(str(theory_raw or "0"))
                        practical = Decimal(str(practical_raw or "0"))
                        total = (theory + practical).quantize(Decimal("0.01"))

                        full_marks = Decimal(str(mark_entry.subject.full_marks or 100))
                        percentage = ((total / full_marks) * Decimal("100")).quantize(Decimal("0.01")) if full_marks > 0 else Decimal("0.00")

                        grade_result = calculate_grade_and_gpa(percentage)
                        gpa = min(grade_result["gpa"], Decimal("4.00"))

                        mark_entry.theory_marks = theory
                        mark_entry.practical_marks = practical
                        mark_entry.total_marks = total
                        mark_entry.percentage = percentage
                        mark_entry.grade = grade_result["grade"]
                        mark_entry.gpa = gpa
                        mark_entry.remarks = remarks
                        mark_entry.save()

                        messages.success(request, f"Mark entry for {mark_entry.student} updated successfully.")
                    except Exception as e:
                        messages.error(request, f"Failed to update mark entry: {str(e)}")

        query_string = request.META.get("QUERY_STRING", "")
        if query_string:
            return redirect(f"{request.path}?{query_string}")
        return redirect("academics:marks_verify")

    # ========================================================
    # GET: FILTERING & RETRIEVAL
    # ========================================================
    qs = MarkEntry.objects.select_related(
        "student",
        "student__user",
        "school_class",
        "section",
        "subject",
        "exam",
        "academic_year",
    ).all()

    year_id = request.GET.get("academic_year", "").strip()
    class_id = request.GET.get("school_class", "").strip()
    section_id = request.GET.get("section", "").strip()
    subject_id = request.GET.get("subject", "").strip()
    exam_id = request.GET.get("exam", "").strip()
    status_filter = request.GET.get("status", "").strip()
    search_query = request.GET.get("search", "").strip()

    if year_id.isdigit():
        qs = qs.filter(academic_year_id=int(year_id))
    if class_id.isdigit():
        qs = qs.filter(school_class_id=int(class_id))
    if section_id.isdigit():
        qs = qs.filter(section_id=int(section_id))
    if subject_id.isdigit():
        qs = qs.filter(subject_id=int(subject_id))
    if exam_id.isdigit():
        qs = qs.filter(exam_id=int(exam_id))
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search_query:
        qs = qs.filter(
            Q(student__student_id__icontains=search_query) |
            Q(student__user__first_name__icontains=search_query) |
            Q(student__user__last_name__icontains=search_query) |
            Q(student__roll_no__icontains=search_query)
        )

    # Calculate summary stat metrics
    total_count = qs.count()
    draft_count = qs.filter(status="draft").count()
    submitted_count = qs.filter(status="submitted").count()
    published_count = qs.filter(status="published").count()

    context = {
        "marks_entries": qs.order_by("-id"),
        "total_count": total_count,
        "draft_count": draft_count,
        "submitted_count": submitted_count,
        "published_count": published_count,
        "is_admin_user": is_admin_user,
        "academic_years": AcademicYear.objects.all(),
        "classes": SchoolClass.objects.all(),
        "sections": Section.objects.all(),
        "subjects": Subject.objects.all(),
        "exams": Exam.objects.all(),
        "selected_filters": {
            "academic_year": year_id,
            "school_class": class_id,
            "section": section_id,
            "subject": subject_id,
            "exam": exam_id,
            "status": status_filter,
            "search": search_query,
        },
    }
    return render(request, "teachers/marks_verify.html", context)