from django.urls import path
from . import views
# app_name = 'students'

urlpatterns = [
    path('dashboard/student', views.student_dashboard, name='student_dashboard'),
    path('attendance/', views.individual_student_attendance, name='individual_student_attendance'),
    path('results/', views.student_results, name='student_results'),
    path('timetable/', views.student_timetable, name='student_timetable'),
    path('subjects/', views.student_subjects, name='student_subjects'),
    path('exam-schedule/', views.student_exam_schedule, name='student_exam_schedule'),
    path('leave-request/', views.student_leave_request, name='student_leave_request'),
    path('announcements/', views.student_announcements, name='student_announcements'),
    path('profile/', views.student_profile, name='student_profile'),

    path('students/import/', views.import_students, name='import_students'),
    path('students/import/template/', views.download_student_import_template, name='download_student_import_template'),
    path('students/import/failed-download/', views.download_failed_rows, name='download_failed_rows'),
    path("inactive-alumni/", views.inactive_alumni_students, name="inactive_alumni_students",),
]