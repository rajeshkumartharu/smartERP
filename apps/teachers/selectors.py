from django.db.models import Q
from apps.academics.models import (
    SchoolClass, Section, Subject, AcademicYear, Exam, MarkEntry, TeacherSubjectAssignment
)
from apps.students.models import Student


def get_teacher_classes(teacher=None, academic_year=None):
    """
    Returns distinct SchoolClass queryset assigned to the teacher for the given academic year.
    If teacher is None or is a superuser, returns all classes.
    """
    if academic_year is None:
        academic_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    if teacher is None or getattr(teacher, 'is_superuser', False):
        return SchoolClass.objects.all().distinct()

    qs = TeacherSubjectAssignment.objects.filter(teacher=teacher)
    if academic_year:
        qs = qs.filter(academic_year=academic_year)

    class_ids = qs.values_list('school_class_id', flat=True).distinct()
    return SchoolClass.objects.filter(id__in=class_ids)


def get_teacher_sections(teacher=None, school_class=None, academic_year=None):
    """
    Returns Section queryset associated with a school class (and filtered by teacher assignment if provided).
    """
    if school_class is None:
        return Section.objects.none()

    sections = Section.objects.filter(school_class=school_class)

    if teacher and not getattr(teacher, 'is_superuser', False):
        if academic_year is None:
            academic_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

        assigned_sections = TeacherSubjectAssignment.objects.filter(
            teacher=teacher, school_class=school_class
        )
        if academic_year:
            assigned_sections = assigned_sections.filter(academic_year=academic_year)

        # If teacher is assigned to specific sections (or entire class where section is NULL)
        section_ids = assigned_sections.values_list('section_id', flat=True)
        if None in section_ids:
            # Null section assignment means teacher teaches all sections in class
            return sections
        return sections.filter(id__in=section_ids)

    return sections


def get_teacher_subjects(teacher=None, academic_year=None, school_class=None, section=None):
    """
    Returns distinct Subject queryset assigned to the teacher for specified class & section.
    If teacher is None or superuser, returns all active subjects for that class.
    """
    if academic_year is None:
        academic_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()

    if school_class is None:
        return Subject.objects.none()

    if teacher is None or getattr(teacher, 'is_superuser', False):
        return Subject.objects.filter(
            level=school_class.level, status='active'
        ).distinct()

    qs = TeacherSubjectAssignment.objects.filter(
        teacher=teacher,
        school_class=school_class
    )
    if academic_year:
        qs = qs.filter(academic_year=academic_year)

    if section:
        qs = qs.filter(Q(section=section) | Q(section__isnull=True))

    subject_ids = qs.values_list('subject_id', flat=True).distinct()
    return Subject.objects.filter(id__in=subject_ids, status='active')


def get_students(school_class, section=None, academic_year=None):
    """
    Returns queryset of active students for given class, section, and academic year.
    Uses select_related for optimized performance.
    """
    if not school_class:
        return Student.objects.none()

    qs = Student.objects.filter(school_class=school_class, status='active').select_related('user', 'school_class', 'section', 'academic_year')

    if section:
        qs = qs.filter(section=section)
    if academic_year:
        qs = qs.filter(academic_year=academic_year)

    return qs.order_by('roll_no', 'user__first_name')


def get_existing_marks(academic_year, school_class, section, subject, exam):
    """
    Returns dictionary mapping student_id -> MarkEntry instance for quick lookup during AJAX load.
    Uses select_related to optimize DB execution.
    """
    qs = MarkEntry.objects.filter(
        academic_year=academic_year,
        school_class=school_class,
        subject=subject,
        exam=exam
    ).select_related('student', 'student__user', 'entered_by')

    if section:
        qs = qs.filter(section=section)

    return {mark.student_id: mark for mark in qs}


def get_exams_for_selection(academic_year=None):
    """
    Returns available exams ordered by start_date.
    """
    qs = Exam.objects.all()
    if academic_year:
        qs = qs.filter(Q(academic_year=academic_year) | Q(academic_year__isnull=True))
    return qs.order_by('-start_date')
