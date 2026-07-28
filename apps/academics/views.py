from django.db.models.fields import AutoFieldMixin
from django.urls import resolvers
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404

from apps.core.decorators import role_required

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
# Shared delete view (used by all 9 tables' row "Delete" buttons)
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


@role_required('teacher', 'admin')
def marks_entry(request):
    from apps.academics.models import Assessment, MarksEntry
    from apps.students.models import Student
    # pyrefly: ignore [missing-import]
    from apps.academics.services import create_marks_entry_bulk

    assessments = Assessment.objects.select_related('subject', 'school_class', 'section', 'term').all()
    if request.user.role == 'teacher':
        try:
            teacher = request.user.teacher_profile
            assessments = assessments.filter(created_by=teacher)
        except Exception:
            assessments = assessments.none()

    selected_assessment = None
    students = []
    existing_entries = {}

    assessment_id = request.GET.get('assessment') or request.POST.get('assessment')
    if assessment_id:
        selected_assessment = get_object_or_404(Assessment, pk=assessment_id)
        student_qs = Student.objects.filter(
            school_class=selected_assessment.school_class,
            status='active'
        )
        if selected_assessment.section:
            student_qs = student_qs.filter(section=selected_assessment.section)
        students = student_qs.select_related('user').order_by('roll_no', 'user__first_name')

        entries = MarksEntry.objects.filter(assessment=selected_assessment)
        existing_entries = {entry.student_id: entry for entry in entries}

    if request.method == 'POST' and selected_assessment:
        try:
            marks_data = []
            for student in students:
                marks_val = request.POST.get(f'marks_{student.id}')
                remarks = request.POST.get(f'remarks_{student.id}', '')
                if marks_val is not None and marks_val.strip() != '':
                    marks_data.append({
                        'student_id': student.id,
                        'marks_obtained': float(marks_val),
                        'remarks': remarks
                    })
            
            create_marks_entry_bulk(selected_assessment.id, marks_data, request.user)
            messages.success(request, f"Marks saved successfully for assessment: {selected_assessment.name}")
            return redirect(f"{request.path}?assessment={selected_assessment.id}")
        except Exception as e:
            messages.error(request, f"Error saving marks: {e}")

    context = {
        'assessments': assessments,
        'selected_assessment': selected_assessment,
        'students': students,
        'existing_entries': existing_entries,
        'active_page': 'marks_entry'
    }
    return render(request, 'academics/marks_entry.html', context)


@role_required('admin')
def marks_verify(request):
    from apps.academics.models import MarksEntry
    # pyrefly: ignore [missing-import]
    from apps.academics.services import verify_marks_entry

    unverified_entries = MarksEntry.objects.filter(is_verified=False).select_related(
        'student', 'student__user', 'assessment', 'assessment__subject', 'assessment__term'
    ).order_by('-created_at')

    if request.method == 'POST':
        entry_ids = request.POST.getlist('entry_ids')
        if entry_ids:
            try:
                count = 0
                for entry_id in entry_ids:
                    verify_marks_entry(entry_id, request.user)
                    count += 1
                messages.success(request, f"Successfully verified {count} marks entries.")
            except Exception as e:
                messages.error(request, f"Error verifying marks: {e}")
        else:
            messages.warning(request, "No entries selected.")
        return redirect(request.path)

    context = {
        'unverified_entries': unverified_entries,
        'active_page': 'marks_verify'
    }
    return render(request, 'academics/marks_verify.html', context)