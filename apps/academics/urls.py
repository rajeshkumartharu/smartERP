"""
apps/academics/urls.py

Wire this into your project's root urls.py, e.g.:
    path('academics/', include('apps.academics.urls')),
"""

from django.urls import path
from . import views
app_name = "academics"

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
    path('assigned-class-teacher/', views.assigned_class_teacher_list, name='assigned_class_teacher'),
    path('assigned-class-teacher/list/', views.assigned_class_teacher_list, name='assigned_class_teacher_list'),
    path('assigned-class-teacher/<int:pk>/edit/', views.assigned_class_teacher_edit, name='assigned_class_teacher_edit'),
    path('class-timetable/', views.class_timetable_list, name='class_timetable'),
    path('class-timetable/list/', views.class_timetable_list, name='class_timetable_list'),
    path('class-timetable/<int:pk>/edit/', views.class_timetable_edit, name='class_timetable_edit'),
    path('exam-schedule/', views.exam_schedule_list, name='exam_schedule'),
    path('exam-schedule/list/', views.exam_schedule_list, name='exam_schedule_list'),
    path('exam-schedule/<int:pk>/edit/', views.exam_schedule_edit, name='exam_schedule_edit'),
    path('teacher-timetable/', views.teacher_timetable, name='teacher_timetable'),
    path('teacher-timetable/list/', views.teacher_timetable, name='teacher_timetable_list'),

    # Shared delete endpoint used by every table's row "Delete" button.
    path('<slug:slug>/<int:pk>/delete/', views.academics_delete, name='academics_delete'),

    path(
        "teacher/marks/",
        views.teacher_marks_entry,
        name="teacher_marks_entry"
    ),

    path(
        "teacher/marks/load/",
        views.teacher_marks_load,
        name="teacher_marks_load"
    ),

    path(
        "teacher/marks/save/",
        views.teacher_marks_save,
        name="teacher_marks_save"
    ),
    path(
        "teacher/marks/<int:mark_id>/delete/",
        views.teacher_marks_delete,
        name="teacher_marks_delete"
    ),
    path(
        "teacher/marks/verify/",
        views.marks_verify,
        name="marks_verify",
    ),
]