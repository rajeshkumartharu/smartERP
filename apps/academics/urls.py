"""
apps/academics/urls.py

Wire this into your project's root urls.py, e.g.:
    path('academics/', include('apps.academics.urls')),
"""

from django.urls import path
from . import views

urlpatterns = [
    path('years/', views.academic_year_list, name='academic_year_list'),
    path("academic-years/<int:year_id>/delete/", views.delete_academic_year, name="delete_academic_year"),
    path('academic-year/<int:pk>/edit/', views.academic_year_edit, name='academic_year_edit'),
    path('levels/', views.level_list, name='level_list'),
    path('levels/<int:pk>/edit/', views.level_edit, name='level_edit'),
    path('classes/', views.class_list, name='class_list'),
    path('classes/<int:pk>/edit/', views.class_edit, name='class_edit'),
    path('sections/', views.section_list, name='section_list'),
    path('sections/<int:pk>/edit/', views.section_edit, name='section_edit'),
    path('faculties/', views.faculty_list, name='faculty_list'),
    path('faculties/<int:pk>/edit/', views.faculty_edit, name='faculty_edit'),
    path('shifts/', views.shift_list, name='shift_list'),
    path('shifts/<int:pk>/edit/', views.shift_edit, name='shift_edit'),
    path('subjects/', views.subject_list, name='subject_list'),
    path('subjects/<int:pk>/edit/', views.subject_edit, name='subject_edit'),
    path('subject-class-mapping/', views.subject_class_mapping_list, name='subject_class_mapping_list'),
    path('subject-class-mapping/<int:pk>/edit/', views.subject_class_mapping_edit, name='subject_class_mapping_edit'),
    path('teacher-subject-assignment/', views.teacher_subject_assignment_list, name='teacher_subject_assignment_list'),
    path('teacher-subject-assignment/<int:pk>/edit/', views.teacher_subject_assignment_edit, name='teacher_subject_assignment_edit'),

    # Shared delete endpoint used by every table's row "Delete" button.
    path('<slug:slug>/<int:pk>/delete/', views.academics_delete, name='academics_delete'),

    # Marks Entry & Verification
    path('marks/entry/', views.marks_entry, name='marks_entry'),
    path('marks/verify/', views.marks_verify, name='marks_verify'),
]