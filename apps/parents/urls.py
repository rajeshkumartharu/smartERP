from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/parent', views.parent_dashboard, name='parent_dashboard'),
    path('parent/profile/', views.parent_profile, name='parent_profile'),
    path('parent/children-status/', views.parent_children_status, name='parent_children_status'),
]


