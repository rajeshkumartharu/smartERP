from django import forms
from apps.academics.models import AcademicYear, SchoolClass, Section, Subject, Exam, MarkEntry


class MarksEntryFilterForm(forms.Form):
    academic_year = forms.ModelChoiceField(
        queryset=AcademicYear.objects.all(),
        required=True,
        empty_label="Select Academic Year",
        widget=forms.Select(attrs={
            'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm',
            'x-model': 'filters.academic_year'
        })
    )
    school_class = forms.ModelChoiceField(
        queryset=SchoolClass.objects.all(),
        required=True,
        empty_label="Select Class",
        widget=forms.Select(attrs={
            'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm',
            'x-model': 'filters.school_class'
        })
    )
    section = forms.ModelChoiceField(
        queryset=Section.objects.all(),
        required=False,
        empty_label="All Sections",
        widget=forms.Select(attrs={
            'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm',
            'x-model': 'filters.section'
        })
    )
    subject = forms.ModelChoiceField(
        queryset=Subject.objects.filter(status='active'),
        required=True,
        empty_label="Select Subject",
        widget=forms.Select(attrs={
            'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm',
            'x-model': 'filters.subject'
        })
    )
    exam = forms.ModelChoiceField(
        queryset=Exam.objects.all(),
        required=True,
        empty_label="Select Exam",
        widget=forms.Select(attrs={
            'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm',
            'x-model': 'filters.exam'
        })
    )

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        active_year = AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.order_by('-start_date').first()
        if active_year and not self.initial.get('academic_year'):
            self.fields['academic_year'].initial = active_year.id

        if teacher and not getattr(teacher, 'is_superuser', False):
            from .selectors import get_teacher_classes, get_exams_for_selection
            teacher_classes = get_teacher_classes(teacher, active_year)
            if teacher_classes.exists():
                self.fields['school_class'].queryset = teacher_classes
            teacher_exams = get_exams_for_selection(active_year)
            if teacher_exams.exists():
                self.fields['exam'].queryset = teacher_exams


class MarksEntryForm(forms.ModelForm):
    class Meta:
        model = MarkEntry
        fields = ['student', 'academic_year', 'school_class', 'section', 'subject', 'exam',
                  'theory_marks', 'practical_marks', 'total_marks', 'percentage', 'grade', 'remarks', 'status']
        widgets = {
            'student': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'academic_year': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'school_class': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'section': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'subject': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'exam': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'theory_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '0', 'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'practical_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '0', 'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
            'total_marks': forms.NumberInput(attrs={'step': '0.5', 'readonly': 'readonly', 'class': 'w-full rounded-lg border-slate-300 bg-slate-100 text-sm shadow-sm'}),
            'percentage': forms.NumberInput(attrs={'step': '0.01', 'readonly': 'readonly', 'class': 'w-full rounded-lg border-slate-300 bg-slate-100 text-sm shadow-sm'}),
            'grade': forms.TextInput(attrs={'readonly': 'readonly', 'class': 'w-full rounded-lg border-slate-300 bg-slate-100 text-sm shadow-sm font-bold'}),
            'remarks': forms.TextInput(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm', 'placeholder': 'Optional remarks'}),
            'status': forms.Select(attrs={'class': 'w-full rounded-lg border-slate-300 text-sm focus:border-indigo-500 focus:ring-indigo-500 shadow-sm'}),
        }

    def clean_theory_marks(self):
        theory = self.cleaned_data.get('theory_marks')
        if theory is not None and theory < 0:
            raise forms.ValidationError("Theory marks cannot be negative.")
        return theory

    def clean_practical_marks(self):
        practical = self.cleaned_data.get('practical_marks')
        if practical is not None and practical < 0:
            raise forms.ValidationError("Practical marks cannot be negative.")
        return practical
