from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/student', views.student_dashboard, name='student_dashboard'),
    path('students/import/', views.import_students, name='import_students'),
    path('students/import/template/', views.download_student_import_template, name='download_student_import_template'),
    path('students/import/failed-download/', views.download_failed_rows, name='download_failed_rows'),
]