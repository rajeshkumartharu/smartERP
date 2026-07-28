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
)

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
        fields = ['name', 'code', 'level', 'full_marks', 'pass_marks', 'is_elective', 'status']
        labels = {
            'name': 'Subject Name',
            'code': 'Subject Code',
            'level': 'Academic Level',
            'full_marks': 'Full Marks',
            'pass_marks': 'Pass Marks',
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