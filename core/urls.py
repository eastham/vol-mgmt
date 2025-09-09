from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('signup/', views.signup, name='signup'),
    path('dashboard/', views.volunteer_dashboard, name='volunteer_dashboard'),
    path('calendar/', views.calendar_signup, name='calendar_signup'),
    path('shifts/available/', views.available_shifts, name='available_shifts'),
    path('shifts/calendar/', views.calendar_shifts, name='calendar_shifts'),
    path('shifts/<int:shift_id>/signup/', views.signup_for_shift, name='signup_for_shift'),
    path('enrollment/<int:enrollment_id>/cancel/', views.cancel_shift, name='cancel_shift'),
    path('teams/', views.team_list, name='team_list'),
    path('teams/<int:team_id>/join/', views.join_team, name='join_team'),
    path('profile/', views.user_profile, name='user_profile'),
    
    # Admin views
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin/team/<int:team_id>/', views.team_admin, name='team_admin'),
    path('admin/team/<int:team_id>/jobs/', views.manage_jobs, name='manage_jobs'),
    path('admin/team/<int:team_id>/shifts/', views.manage_shifts, name='manage_shifts'),
    path('admin/team/<int:team_id>/members/', views.team_membership, name='team_membership'),
    path('admin/duty-tracker/', views.duty_tracker, name='duty_tracker'),
    path('admin/checkin/', views.checkin_dashboard, name='checkin_dashboard'),
    path('admin/performance/', views.performance_feedback, name='performance_feedback'),
    path('admin/custom-fields/', views.custom_fields, name='custom_fields'),
    path('admin/users/', views.user_management, name='user_management'),
]