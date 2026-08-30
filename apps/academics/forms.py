"""
apps/academics/forms.py

ModelForms for the Academic Structure section (Academic Years, Levels,
Classes, Sections, Faculties, Shifts, Subjects, Subject-Class Mapping,
Teacher Subject Assignment).

All forms share a Tailwind input style via TailwindFormMixin so templates
can just render {{ form.field }} and get consistent styling for free —
including on ForeignKey fields, which become <select> dropdowns
automatically populated from the DB (Level.objects.all(), etc.) via
Django's ModelChoiceField.
"""

from django import forms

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
from apps.attendances.models import ClassTeacherAssignment

INPUT_CLASS = (
    "w-full border border-slate-200 rounded-lg px-3 py-2 text-sm "
    "focus:outline-none focus:border-brand-500 focus:ring-1 focus:ring-brand-500"
)
CHECKBOX_CLASS = "w-4 h-4 text-brand-500 border-slate-300 rounded focus:ring-brand-500"


class TailwindFormMixin:
    """Applies consistent Tailwind classes to every field's widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault('class', CHECKBOX_CLASS)
            else:
                existing = widget.attrs.get('class', '')
                widget.attrs['class'] = f"{existing} {INPUT_CLASS}".strip()


# ---------------------------------------------------------------------------

class AcademicYearForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ['name', 'start_date', 'end_date', 'is_current', 'status']
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'end_date': forms.DateInput(attrs={'type': 'date'}),
        }


class LevelForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Level
        fields = ['name', 'code', 'order', 'uses_faculty', 'uses_shift']


class SchoolClassForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = SchoolClass
        fields = ['level', 'name', 'order']
        labels = {
            'level': 'Academic Level',
            'name': 'Class Name',
            'order': 'Display Order',
        }
        help_texts = {
            'level': 'Select the overarching academic level.',
            'name': 'e.g. Class 10 or Grade 1',
            'order': 'Sorting order number (lowest displays first).',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Class 10'}),
            'order': forms.NumberInput(attrs={'placeholder': 'e.g. 10', 'min': 0}),
        }


class SectionForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Section
        fields = ['school_class', 'name', 'capacity']
        labels = {
            'school_class': 'Class',
            'name': 'Section Name',
            'capacity': 'Student Capacity',
        }
        help_texts = {
            'school_class': 'Select the class this section belongs to.',
            'name': 'e.g. A, B, Rose, Newton',
            'capacity': 'Maximum number of students allowed in this section.',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Section A'}),
            'capacity': forms.NumberInput(attrs={'placeholder': 'e.g. 40', 'min': 1}),
        }


class FacultyForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Faculty
        fields = ['level', 'name', 'code']
        labels = {
            'level': 'Academic Level',
            'name': 'Faculty Name',
            'code': 'Faculty Code',
        }
        help_texts = {
            'level': 'Level requiring faculty stream (e.g. +2 College).',
            'name': 'e.g. Science, Management, Humanities',
            'code': 'e.g. SCI, MGMT, HUM',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Science'}),
            'code': forms.TextInput(attrs={'placeholder': 'e.g. SCI'}),
        }


class ShiftForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Shift
        fields = ['name', 'start_time', 'end_time']
        labels = {
            'name': 'Shift Name',
            'start_time': 'Start Time',
            'end_time': 'End Time',
        }
        help_texts = {
            'name': 'e.g. Morning Shift, Day Shift',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Morning Shift'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
        }


class SubjectForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Subject
        fields = ['name', 'code', 'level', 'full_marks', 'pass_marks', 'has_practical', 'theory_full_marks', 'practical_full_marks', 'is_elective', 'status']
        labels = {
            'name': 'Subject Name',
            'code': 'Subject Code',
            'level': 'Academic Level',
            'full_marks': 'Full Marks',
            'pass_marks': 'Pass Marks',
            'has_practical': 'Has Practical Component',
            'theory_full_marks': 'Theory Max Marks',
            'practical_full_marks': 'Practical Max Marks',
            'is_elective': 'Is Elective Subject',
            'status': 'Status',
        }
        help_texts = {
            'code': 'Unique code for this subject (e.g. MATH101).',
            'full_marks': 'Total maximum marks (e.g. 100).',
            'pass_marks': 'Minimum required pass marks (e.g. 40).',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Mathematics'}),
            'code': forms.TextInput(attrs={'placeholder': 'e.g. MATH101'}),
            'full_marks': forms.NumberInput(attrs={'placeholder': '100', 'min': 1}),
            'pass_marks': forms.NumberInput(attrs={'placeholder': '40', 'min': 1}),
            'theory_full_marks': forms.NumberInput(attrs={'placeholder': '80', 'min': 0}),
            'practical_full_marks': forms.NumberInput(attrs={'placeholder': '20', 'min': 0}),
        }


class SubjectClassMappingForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = SubjectClassMapping
        fields = ['academic_year', 'school_class', 'subject', 'is_compulsory']
        labels = {
            'academic_year': 'Academic Year',
            'school_class': 'Class',
            'subject': 'Subject',
            'is_compulsory': 'Compulsory Subject',
        }
        help_texts = {
            'academic_year': 'The academic year for which this subject mapping applies.',
            'school_class': 'Select class to map subject onto.',
            'subject': 'Select subject to assign to this class.',
            'is_compulsory': 'Tick if mandatory for all enrolled students in this class.',
        }


class TeacherSubjectAssignmentForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = TeacherSubjectAssignment
        fields = ['teacher', 'subject', 'school_class', 'section', 'academic_year']
        labels = {
            'teacher': 'Teacher',
            'subject': 'Subject',
            'school_class': 'Class',
            'section': 'Section (Optional)',
            'academic_year': 'Academic Year',
        }
        help_texts = {
            'section': 'Leave blank to assign this teacher to the entire class.',
        }


class ClassTeacherAssignmentForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = ClassTeacherAssignment
        fields = ['teacher', 'academic_year', 'school_class', 'section', 'is_active']
        labels = {
            'teacher': 'Class Teacher',
            'academic_year': 'Academic Year',
            'school_class': 'Class',
            'section': 'Section',
            'is_active': 'Active Status',
        }
        help_texts = {
            'section': 'Select section for this class teacher assignment.',
            'is_active': 'Mark if this is the active class teacher for this class section.',
        }

    def clean(self):
        cleaned_data = super().clean()
        teacher = cleaned_data.get('teacher')
        academic_year = cleaned_data.get('academic_year')
        school_class = cleaned_data.get('school_class')
        section = cleaned_data.get('section')
        is_active = cleaned_data.get('is_active')

        if is_active and academic_year:
            # 1. One teacher can only be assigned as active class teacher for ONE class-section in an academic year
            if teacher:
                teacher_existing = ClassTeacherAssignment.objects.filter(
                    academic_year=academic_year,
                    teacher=teacher,
                    is_active=True
                )
                if self.instance and self.instance.pk:
                    teacher_existing = teacher_existing.exclude(pk=self.instance.pk)
                if teacher_existing.exists():
                    current_assignment = teacher_existing.first()
                    raise forms.ValidationError(
                        f"Teacher '{teacher}' is already assigned as active Class Teacher for "
                        f"Class {current_assignment.school_class.name} - Section {current_assignment.section.name} in {academic_year.name}. "
                        "A teacher can only be assigned as Class Teacher for one class."
                    )

            # 2. One class-section can only have ONE active class teacher in an academic year
            if school_class and section:
                class_existing = ClassTeacherAssignment.objects.filter(
                    academic_year=academic_year,
                    school_class=school_class,
                    section=section,
                    is_active=True
                )
                if self.instance and self.instance.pk:
                    class_existing = class_existing.exclude(pk=self.instance.pk)
                if class_existing.exists():
                    active_assign = class_existing.first()
                    raise forms.ValidationError(
                        f"Class {school_class.name} - Section {section.name} already has an active Class Teacher "
                        f"('{active_assign.teacher}') in {academic_year.name}."
                    )

        return cleaned_data


class ClassTimetableForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = ClassTimetable
        fields = [
            'academic_year', 'school_class', 'section', 'subject',
            'teacher', 'day_of_week', 'start_time', 'end_time', 'room_number'
        ]
        labels = {
            'academic_year': 'Academic Year',
            'school_class': 'Class',
            'section': 'Section (Optional)',
            'subject': 'Subject',
            'teacher': 'Teacher (Optional)',
            'day_of_week': 'Day of Week',
            'start_time': 'Start Time',
            'end_time': 'End Time',
            'room_number': 'Room / Hall Number',
        }
        widgets = {
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
            'room_number': forms.TextInput(attrs={'placeholder': 'e.g. Room 101'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')
        school_class = cleaned_data.get('school_class')
        section = cleaned_data.get('section')

        if start_time and end_time and end_time <= start_time:
            raise forms.ValidationError("End time must be later than start time.")

        if section and school_class and section.school_class_id != school_class.id:
            raise forms.ValidationError(f"Section {section.name} does not belong to Class {school_class.name}.")

        return cleaned_data


class ExamScheduleForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = ExamSchedule
        fields = [
            'exam', 'school_class', 'section', 'subject',
            'exam_date', 'start_time', 'end_time', 'room_number',
            'max_marks', 'pass_marks'
        ]
        labels = {
            'exam': 'Examination',
            'school_class': 'Class',
            'section': 'Section (Optional)',
            'subject': 'Subject',
            'exam_date': 'Exam Date',
            'start_time': 'Start Time',
            'end_time': 'End Time',
            'room_number': 'Room / Hall',
            'max_marks': 'Max Marks',
            'pass_marks': 'Pass Marks',
        }
        widgets = {
            'exam_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'type': 'time'}),
            'room_number': forms.TextInput(attrs={'placeholder': 'e.g. Hall A / Room 204'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get('start_time')
        end_time = cleaned_data.get('end_time')
        max_marks = cleaned_data.get('max_marks')
        pass_marks = cleaned_data.get('pass_marks')
        school_class = cleaned_data.get('school_class')
        section = cleaned_data.get('section')

        if start_time and end_time and end_time <= start_time:
            raise forms.ValidationError("End time must be later than start time.")

        if max_marks is not None and pass_marks is not None and pass_marks > max_marks:
            raise forms.ValidationError("Pass marks cannot exceed maximum marks.")

        if section and school_class and section.school_class_id != school_class.id:
            raise forms.ValidationError(f"Section {section.name} does not belong to Class {school_class.name}.")

        return cleaned_data