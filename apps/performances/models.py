from django.db import models
from apps.academics.models import TimeStampedModel, AcademicYear
from apps.students.models import Student

class StudentEvaluation(TimeStampedModel):
    STATUS_CHOICES = (
        ('excellent', 'Excellent'),
        ('good', 'Good'),
        ('average', 'Average'),
        ('at_risk', 'At Risk'),
    )

    student = models.ForeignKey(
        Student, 
        on_delete=models.CASCADE, 
        related_name='performance_evaluations'
    )
    academic_year = models.ForeignKey(
        AcademicYear, 
        on_delete=models.CASCADE, 
        related_name='performance_evaluations'
    )
    
    # Academics Metrics (Derived)
    overall_gpa = models.DecimalField(max_digits=3, decimal_places=2, default=0.00)
    academic_average = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    total_exams_evaluated = models.PositiveIntegerField(default=0)
    failed_subjects_count = models.PositiveIntegerField(default=0)

    # Attendance Metrics (Derived)
    attendance_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    total_attendance_days = models.PositiveIntegerField(default=0)
    absent_days = models.PositiveIntegerField(default=0)
    late_days = models.PositiveIntegerField(default=0)

    # Composite Scores & Status
    performance_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    risk_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='average')
    
    # Detailed Risk Flags (JSON list of strings, e.g. ["Low Attendance (<75%)", "Failed Math"])
    risk_indicators = models.JSONField(default=list, blank=True)
    
    last_evaluated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'academic_year')
        ordering = ['-performance_score']
        indexes = [
            models.Index(fields=['academic_year', 'status']),
            models.Index(fields=['student', 'academic_year']),
        ]

    def __str__(self):
        return f"{self.student} ({self.academic_year.name}) - Status: {self.get_status_display()}"
