from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/admin/', views.admin_dashboard, name='admin_dashboard'),

    path('students/', views.student_list, name='student_list'),
    path('students/<int:pk>/', views.student_detail, name='student_detail'),
    path('students/<int:pk>/update/', views.student_update, name='student_update'),
    path('students/<int:pk>/toggle-active/', views.student_toggle_active, name='student_toggle_active'),

     # ==========================
    # Parent URLs
    # ==========================

    path('parents/', views.parent_list, name='parent_list'),
    path('parents/<int:pk>/', views.parent_detail, name='parent_detail'),
    path('parents/<int:pk>/update/', views.parent_update, name='parent_update'),
    path('parents/<int:pk>/toggle-active/', views.parent_toggle_active, name='parent_toggle_active'),
    path('parents/<int:pk>/delete/', views.parent_delete, name='parent_delete'),
   
    # ==========================
        # Teacher URLs
    # ==========================

    path('teachers/', views.teacher_list, name='teacher_list'),
    path('teachers/<int:pk>/', views.teacher_detail, name='teacher_detail'),
    path('teachers/<int:pk>/update/', views.teacher_update, name='teacher_update'),
    path('teachers/<int:pk>/toggle-active/', views.teacher_toggle_active, name='teacher_toggle_active'),
    path('teachers/<int:pk>/delete/', views.teacher_delete, name='teacher_delete'),

    # ==========================
    # Announcement URLs
    # ==========================
    path('announcements/', views.announcement_list, name='admin_announcements'),
    path('announcements/create/', views.announcement_create, name='admin_announcement_create'),
    path('announcements/<int:pk>/delete/', views.announcement_delete, name='admin_announcement_delete'),
    path('announcements/<int:pk>/toggle-pin/', views.announcement_toggle_pin, name='admin_announcement_toggle_pin'),
    path('notifications/history/', views.notification_history, name='notification_history'),
    # ==========================
    # Results & Examinations URLs
    # ==========================
    path('results/', views.admin_results_view, name='admin_results'),
    path('results/list/', views.admin_results_view, name='result_list'),
    path('report-cards/', views.admin_report_cards_view, name='report_cards'),
    path('grade-rules/', views.admin_grade_rules_view, name='grade_rules'),
]