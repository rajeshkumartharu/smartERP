from django.urls import path
from . import views

# app_name = 'performances'

urlpatterns = [
    path('at-risk/', views.at_risk_students_view, name='at_risk_students'),
    path('admin/evaluations/', views.student_evaluations_view, name='admin_student_evaluations'),
    path('evaluations/', views.student_evaluations_view, name='student_evaluations'),

    path('admin/trends/', views.performance_trends_view, name='performance_trends'),
    path('admin/recommendations/', views.admin_recommendations_view, name='admin_recommendations'),
    path('recommendations/', views.admin_recommendations_view, name='teacher_recommendations'),

]

