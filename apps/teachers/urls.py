from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/teacher', views.teacher_dashboard, name='teacher_dashboard'),

    # Teacher Marks Entry & Verification URLs
    path('marks-entry/', views.teacher_marks_entry, name='teacher_marks_entry'),
    path('marks-entry/alias/', views.teacher_marks_entry, name='marks_entry'),
    path('marks-entry/load/', views.load_students, name='teacher_marks_load'),
    path('marks-entry/save/', views.save_marks, name='teacher_marks_save'),
    path('marks-entry/edit/<int:pk>/', views.edit_marks, name='teacher_marks_edit'),
    path('marks-entry/delete/<int:pk>/', views.delete_marks, name='teacher_marks_delete'),
    path('marks-verify/', views.marks_verify, name='marks_verify'),
]