from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from django.core.exceptions import ValidationError
from apps.academics.models import (
    AcademicYear, SchoolClass, Section, Subject, Exam, MarkEntry
)
from apps.students.models import Student


def calculate_total(theory_marks, practical_marks):
    """
    Calculates total marks from theory and practical inputs.
    Handles None / blank values gracefully.
    """
    t = Decimal(str(theory_marks)) if theory_marks not in (None, '') else Decimal('0.00')
    p = Decimal(str(practical_marks)) if practical_marks not in (None, '') else Decimal('0.00')
    return (t + p).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def calculate_percentage(total_marks, full_marks):
    """
    Calculates percentage based on total marks obtained and full marks of the subject.
    """
    tot = Decimal(str(total_marks)) if total_marks not in (None, '') else Decimal('0.00')
    fm = Decimal(str(full_marks)) if full_marks not in (None, '') else Decimal('100.00')

    if fm <= 0:
        return Decimal('0.00')

    perc = (tot / fm) * Decimal('100.00')
    return perc.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def calculate_grade(percentage):
    """
    Returns letter grade based on percentage value:
    - 90 - 100: A+
    - 80 - 89: A
    - 70 - 79: B+
    - 60 - 69: B
    - 50 - 59: C+
    - 40 - 49: C
    - Below 40: F
    """
    p = float(percentage) if percentage is not None else 0.0

    if p >= 90.0:
        return 'A+'
    elif p >= 80.0:
        return 'A'
    elif p >= 70.0:
        return 'B+'
    elif p >= 60.0:
        return 'B'
    elif p >= 50.0:
        return 'C+'
    elif p >= 40.0:
        return 'C'
    else:
        return 'F'


def validate_marks(theory_marks, practical_marks, full_marks, theory_max=None, practical_max=None):
    """
    Validates theory and practical mark bounds.
    Returns tuple of (is_valid, list_of_error_messages).
    """
    errors = []

    t = Decimal(str(theory_marks)) if theory_marks not in (None, '') else Decimal('0.00')
    p = Decimal(str(practical_marks)) if practical_marks not in (None, '') else Decimal('0.00')

    if t < 0:
        errors.append("Theory marks cannot be negative.")
    if p < 0:
        errors.append("Practical marks cannot be negative.")

    if theory_max is not None and t > Decimal(str(theory_max)):
        errors.append(f"Theory marks ({t}) exceed maximum allowable theory marks ({theory_max}).")

    if practical_max is not None and p > Decimal(str(practical_max)):
        errors.append(f"Practical marks ({p}) exceed maximum allowable practical marks ({practical_max}).")

    fm = Decimal(str(full_marks)) if full_marks not in (None, '') else Decimal('100.00')
    tot = t + p
    if tot > fm:
        errors.append(f"Total marks ({tot}) cannot exceed Subject Full Marks ({fm}).")

    return (len(errors) == 0, errors)


def bulk_save_marks(teacher, academic_year, school_class, section, subject, exam, marks_data, status='draft'):
    """
    Atomically creates or updates MarkEntry records for a class list.
    `marks_data` is a list of dicts:
    [
        {
            'student_id': 1,
            'theory_marks': 65.5,
            'practical_marks': 20.0,
            'remarks': 'Good performance'
        }, ...
    ]

    Returns tuple (success_count, updated_count, created_count, errors_list)
    """
    errors = []
    created_count = 0
    updated_count = 0

    full_marks = Decimal(str(subject.full_marks)) if subject.full_marks else Decimal('100.00')

    # Convert status to valid choice
    status = status.lower() if status in ('draft', 'submitted', 'published') else 'draft'

    with transaction.atomic():
        # Pre-fetch existing entries for performance optimization
        existing_marks_qs = MarkEntry.objects.filter(
            academic_year=academic_year,
            school_class=school_class,
            subject=subject,
            exam=exam
        )
        if section:
            existing_marks_qs = existing_marks_qs.filter(section=section)

        existing_map = {m.student_id: m for m in existing_marks_qs}

        to_create = []
        to_update = []

        for row in marks_data:
            student_id = row.get('student_id')
            if not student_id:
                continue

            theory_val = row.get('theory_marks')
            practical_val = row.get('practical_marks')
            remarks_val = row.get('remarks', '')

            # Calculations
            t_dec = Decimal(str(theory_val)) if theory_val not in (None, '') else Decimal('0.00')
            p_dec = Decimal(str(practical_val)) if practical_val not in (None, '') else Decimal('0.00')

            tot_dec = calculate_total(t_dec, p_dec)
            perc_dec = calculate_percentage(tot_dec, full_marks)
            grade_val = calculate_grade(perc_dec)

            is_valid, row_errors = validate_marks(t_dec, p_dec, full_marks)
            if not is_valid:
                errors.append(f"Student ID {student_id}: " + "; ".join(row_errors))
                continue

            if student_id in existing_map:
                entry = existing_map[student_id]
                entry.theory_marks = t_dec
                entry.practical_marks = p_dec
                entry.total_marks = tot_dec
                entry.percentage = perc_dec
                entry.grade = grade_val
                entry.remarks = remarks_val
                entry.entered_by = teacher
                entry.status = status
                to_update.append(entry)
            else:
                entry = MarkEntry(
                    student_id=student_id,
                    academic_year=academic_year,
                    school_class=school_class,
                    section=section,
                    subject=subject,
                    exam=exam,
                    theory_marks=t_dec,
                    practical_marks=p_dec,
                    total_marks=tot_dec,
                    percentage=perc_dec,
                    grade=grade_val,
                    remarks=remarks_val,
                    entered_by=teacher,
                    status=status
                )
                to_create.append(entry)

        if to_create:
            MarkEntry.objects.bulk_create(to_create, batch_size=500)
            created_count = len(to_create)

        if to_update:
            MarkEntry.objects.bulk_update(
                to_update,
                fields=['theory_marks', 'practical_marks', 'total_marks', 'percentage', 'grade', 'remarks', 'entered_by', 'status'],
                batch_size=500
            )
            updated_count = len(to_update)

    return (created_count + updated_count, updated_count, created_count, errors)
