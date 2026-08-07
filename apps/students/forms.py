from django import forms
from django.core.exceptions import ValidationError
from apps.students.studentforms import StudentForm


def validate_excel_extension(value):
    if not value.name.lower().endswith('.xlsx'):
        raise ValidationError("Only .xlsx Excel files are allowed. Please upload a valid .xlsx file.")


class StudentBulkImportForm(forms.Form):
    excel_file = forms.FileField(
        label="Upload Excel File (.xlsx)",
        validators=[validate_excel_extension],
        widget=forms.FileInput(attrs={
            'id': 'excelFileInput',
            'accept': '.xlsx',
            'class': 'hidden',
        })
    )
