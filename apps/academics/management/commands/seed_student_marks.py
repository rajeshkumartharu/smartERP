from decimal import Decimal
import random
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import (
    AcademicYear, Level, SchoolClass, Section, Subject,
    SubjectClassMapping, Exam, MarkEntry, StudentEvaluation as AcadStudentEvaluation
)
from apps.performances.models import StudentEvaluation as PerfStudentEvaluation
from apps.students.models import Student
from apps.academics.services import calculate_grade_and_gpa
from apps.performances.academic_service import fetch_student_academic_metrics
from apps.performances.attendance_service import fetch_student_attendance_metrics
from apps.performances.status_engine import compute_student_status


class Command(BaseCommand):
    help = "Seeds comprehensive examination marks for all subjects to analyze student academic performance and status."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting student marks population..."))

        with transaction.atomic():
            # 1. Fetch or initialize active Academic Years
            current_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()
            if not current_year:
                self.stdout.write(self.style.ERROR("No Academic Year found in database."))
                return

            academic_years = list(AcademicYear.objects.all())

            # 2. Ensure standard subjects exist for each level
            level_secondary = Level.objects.filter(code='secondary').first()
            level_plus2 = Level.objects.filter(code='plus2').first()
            level_lower = Level.objects.filter(code='lower_secondary').first()
            level_primary = Level.objects.filter(code='primary').first()

            subjects_by_level = {
                'plus2': [
                    {"name": "Physics", "code": "PHY2025", "theory": 75, "practical": 25},
                    {"name": "Chemistry", "code": "CHEM2025", "theory": 75, "practical": 25},
                    {"name": "Mathmatics", "code": "MATH2025", "theory": 75, "practical": 25},
                    {"name": "Computer", "code": "COM2025", "theory": 75, "practical": 25},
                    {"name": "Nepali", "code": "NEP2025", "theory": 75, "practical": 25},
                    {"name": "English", "code": "ENG2025", "theory": 75, "practical": 25},
                ],
                'secondary': [
                    {"name": "Biology", "code": "BIO2025", "theory": 75, "practical": 25},
                    {"name": "Mathematics", "code": "MATH100", "theory": 75, "practical": 25},
                    {"name": "Physics", "code": "PHY100", "theory": 75, "practical": 25},
                    {"name": "Chemistry", "code": "CHEM100", "theory": 75, "practical": 25},
                    {"name": "English", "code": "ENG100", "theory": 75, "practical": 25},
                    {"name": "Computer Science", "code": "COM100", "theory": 75, "practical": 25},
                ],
                'lower_secondary': [
                    {"name": "Mathematics", "code": "MATH600", "theory": 75, "practical": 25},
                    {"name": "Science", "code": "SCI600", "theory": 75, "practical": 25},
                    {"name": "English", "code": "ENG600", "theory": 75, "practical": 25},
                    {"name": "Social Studies", "code": "SOC600", "theory": 75, "practical": 25},
                ],
                'primary': [
                    {"name": "Mathematics", "code": "MATH100P", "theory": 80, "practical": 20},
                    {"name": "English", "code": "ENG100P", "theory": 80, "practical": 20},
                    {"name": "Nepali", "code": "NEP100P", "theory": 80, "practical": 20},
                ],
            }

            levels_map = {
                'plus2': level_plus2,
                'secondary': level_secondary,
                'lower_secondary': level_lower,
                'primary': level_primary,
            }

            for lvl_code, subj_list in subjects_by_level.items():
                lvl_obj = levels_map.get(lvl_code)
                if not lvl_obj:
                    continue

                for sdef in subj_list:
                    subj_obj, created = Subject.objects.get_or_create(
                        code=sdef['code'],
                        defaults={
                            'name': sdef['name'],
                            'level': lvl_obj,
                            'full_marks': sdef['theory'] + sdef['practical'],
                            'pass_marks': 40,
                            'has_practical': True,
                            'theory_full_marks': sdef['theory'],
                            'practical_full_marks': sdef['practical'],
                            'status': 'active',
                        }
                    )

                    if subj_obj.level != lvl_obj:
                        subj_obj.level = lvl_obj
                        subj_obj.save()

            # 3. Ensure SubjectClassMapping for all classes and subjects
            for school_class in SchoolClass.objects.all():
                level_subjects = Subject.objects.filter(level=school_class.level)
                for year in academic_years:
                    for subj in level_subjects:
                        SubjectClassMapping.objects.get_or_create(
                            academic_year=year,
                            school_class=school_class,
                            subject=subj,
                            defaults={'is_compulsory': True}
                        )

            # 4. Ensure Exams exist for each Academic Year
            exam_definitions = [
                {"name": "First Terminal Examination", "exam_type": "first_term", "terminal": "first", "start_month": 6},
                {"name": "Second Terminal Examination", "exam_type": "second_term", "terminal": "second", "start_month": 9},
                {"name": "Final Examination", "exam_type": "final_exam", "terminal": "final", "start_month": 12},
            ]

            for year in academic_years:
                start_yr = year.start_date.year
                for edef in exam_definitions:
                    s_date = year.start_date.replace(month=edef["start_month"], day=1)
                    e_date = year.start_date.replace(month=edef["start_month"], day=15)
                    Exam.objects.get_or_create(
                        name=f"{edef['name']}",
                        academic_year=year,
                        defaults={
                            'exam_type': edef["exam_type"],
                            'start_date': s_date,
                            'end_date': e_date,
                            'is_published': True,
                            'is_locked': False,
                        }
                    )

            # 5. Pre-defined student performance profiles for meaningful analytics testing
            custom_profiles = {
                # Aarav Sharma -> Outstanding student
                "Aarav Sharma": {"base_pct": 94, "variance": 3, "is_at_risk": False},
                # Saanvi Thapa -> Top Scholar
                "Saanvi Thapa": {"base_pct": 92, "variance": 4, "is_at_risk": False},
                # Nirajan Tharu -> Excellent student
                "Nirajan Tharu": {"base_pct": 86, "variance": 5, "is_at_risk": False},
                # Rohan Karki -> Good student
                "Rohan Karki": {"base_pct": 76, "variance": 6, "is_at_risk": False},
                # Anisha Gurung -> Average student
                "Anisha Gurung": {"base_pct": 64, "variance": 7, "is_at_risk": False},
                # Bibek Adhikari -> At Risk student (fails in 2 subjects)
                "Bibek Adhikari": {"base_pct": 32, "variance": 8, "is_at_risk": True, "fail_subjects": ["Chemistry", "Mathmatics", "Physics"]},
            }

            students = Student.objects.filter(status='active').select_related('user', 'school_class', 'section', 'academic_year')
            entries_created = 0
            entries_updated = 0

            for student in students:
                # Update student's active academic_year to current_year if needed
                if not student.academic_year or student.academic_year != current_year:
                    student.academic_year = current_year
                    student.save()

                st_name = student.user.get_full_name() or student.user.username
                profile = custom_profiles.get(st_name, {"base_pct": random.randint(55, 85), "variance": 8, "is_at_risk": False})

                stu_class = student.school_class
                if not stu_class:
                    continue

                for year in academic_years:
                    mapped_subjects = [m.subject for m in SubjectClassMapping.objects.filter(
                        academic_year=year,
                        school_class=stu_class
                    ).select_related('subject')]

                    if not mapped_subjects:
                        mapped_subjects = list(Subject.objects.filter(level=stu_class.level))

                    exams = Exam.objects.filter(academic_year=year)

                    for exam in exams:
                        term_key = "first"
                        if "second" in exam.exam_type or "Second" in exam.name:
                            term_key = "second"
                        elif "final" in exam.exam_type or "Final" in exam.name:
                            term_key = "final"
                        elif "third" in exam.exam_type or "Third" in exam.name:
                            term_key = "third"

                        for subj in mapped_subjects:
                            # Determine marks obtained
                            if profile.get("is_at_risk") and subj.name in profile.get("fail_subjects", []):
                                target_pct = Decimal(str(random.randint(22, 32)))
                            else:
                                base = profile["base_pct"]
                                var = profile["variance"]
                                target_pct = Decimal(str(max(36, min(99, base + random.randint(-var, var)))))

                            t_max = Decimal(str(subj.theory_full_marks))
                            p_max = Decimal(str(subj.practical_full_marks))
                            f_max = Decimal(str(subj.full_marks))

                            t_marks = round((target_pct / Decimal("100.00")) * t_max, 2)
                            p_marks = round((target_pct / Decimal("100.00")) * p_max, 2)
                            tot_marks = round(t_marks + p_marks, 2)
                            calc_pct = round((tot_marks / f_max) * Decimal("100.00"), 2)

                            grade_info = calculate_grade_and_gpa(calc_pct)

                            entry, created = MarkEntry.objects.update_or_create(
                                student=student,
                                subject=subj,
                                exam=exam,
                                academic_year=year,
                                defaults={
                                    'school_class': stu_class,
                                    'section': student.section,
                                    'exam_terminal': term_key,
                                    'theory_marks': t_marks,
                                    'practical_marks': p_marks,
                                    'total_marks': tot_marks,
                                    'percentage': calc_pct,
                                    'grade': grade_info['grade'],
                                    'gpa': grade_info['gpa'],
                                    'remarks': grade_info['remarks'],
                                    'status': 'published',
                                }
                            )

                            if created:
                                entries_created += 1
                            else:
                                entries_updated += 1

            self.stdout.write(self.style.SUCCESS(
                f"Successfully seeded MarkEntries: {entries_created} created, {entries_updated} updated."
            ))

            # 6. Re-evaluate and Sync StudentEvaluation status for all students and academic years
            evals_synced = 0
            for student in students:
                for year in academic_years:
                    acad_metrics = fetch_student_academic_metrics(student, year)
                    att_metrics = fetch_student_attendance_metrics(student, year)

                    status_eval = compute_student_status(
                        academic_metrics=acad_metrics,
                        attendance_metrics=att_metrics
                    )

                    # Sync Academics StudentEvaluation
                    AcadStudentEvaluation.objects.update_or_create(
                        student=student,
                        academic_year=year,
                        defaults={
                            'overall_gpa': acad_metrics['overall_gpa'],
                            'subject_average': acad_metrics['academic_average'],
                            'attendance_percentage': att_metrics['attendance_percentage'],
                            'performance_score': status_eval['performance_score'],
                            'risk_score': status_eval['risk_score'],
                            'status': status_eval['status'],
                        }
                    )

                    # Sync Performances StudentEvaluation
                    PerfStudentEvaluation.objects.update_or_create(
                        student=student,
                        academic_year=year,
                        defaults={
                            'overall_gpa': acad_metrics['overall_gpa'],
                            'academic_average': acad_metrics['academic_average'],
                            'total_exams_evaluated': acad_metrics['total_exams'],
                            'failed_subjects_count': acad_metrics['failed_subjects_count'],
                            'attendance_percentage': att_metrics['attendance_percentage'],
                            'total_attendance_days': att_metrics.get('total_days', 0),
                            'absent_days': att_metrics.get('absent_days', 0),
                            'late_days': att_metrics.get('late_days', 0),
                            'performance_score': status_eval['performance_score'],
                            'risk_score': status_eval['risk_score'],
                            'status': status_eval['status'],
                            'risk_indicators': status_eval['risk_indicators'],
                        }
                    )
                    evals_synced += 1

            self.stdout.write(self.style.SUCCESS(
                f"Successfully synchronized {evals_synced} StudentEvaluation records!"
            ))
