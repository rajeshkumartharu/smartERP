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

]