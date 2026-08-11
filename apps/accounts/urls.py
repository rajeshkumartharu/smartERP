from django.urls import path
from . import views

urlpatterns = [
    # ── Auth ────────────────────────────────────────────────────────────────
    path('',                  views.login_view,          name='login'),
    path('logout/',           views.logout_view,         name='logout'),
    path('register/student/', views.register_student, name='register_student'),
    path('register/teacher/', views.register_teacher, name='register_teacher'),
    path('register/parent/', views.register_parent, name='register_parent'),

    path('change-password/',  views.change_password_view, name='change_password'),
    path("password/request/", views.request_password_change, name="request_password_change"),
    path("password/request/status/", views.password_request_status, name="password_request_status"),
    path("password/requests/", views.password_change_requests, name="password_change_requests"),
    path("password/requests/<int:request_id>/approve/", views.approve_password_change, name="approve_password_change"),
    path("password/requests/<int:request_id>/reject/", views.reject_password_change, name="reject_password_change"),

    # ── Dashboard dispatcher ─────────────────────────────────────────────────
    path('dashboard/',        views.dashboard,            name='dashboard'),


    # ── Admin user management ─────────────────────────────────────────────────
    path('users/',                              views.user_list_view,      name='user_list'),
    path('users/<int:user_id>/toggle-status/',  views.toggle_user_status,  name='toggle_user_status'),
    path('users/<int:user_id>/reset-password/', views.reset_user_password, name='reset_user_password'),
]
