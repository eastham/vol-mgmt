"""
URL configuration for the volunteer management core app.
URLs are organized by functionality for better maintainability.
"""
from django.urls import path
from core import views

urlpatterns = [
    # =============================================================================
    # PUBLIC URLS - accessible to all users (authenticated and anonymous)
    # =============================================================================
    path('', views.home, name='home'),
    path('signup/', views.signup, name='signup'),
    
    # =============================================================================
    # VOLUNTEER URLS - for authenticated regular users
    # =============================================================================
    # Dashboard and profile
    path('dashboard/', views.volunteer_dashboard, name='volunteer_dashboard'),
    path('dashboard/stats/', views.dashboard_stats, name='dashboard_stats'),
    path('profile/', views.user_profile, name='user_profile'),
    
    # Calendar and shifts
    path('calendar/', views.calendar_signup, name='calendar_signup'),
    path('shifts/available/', views.available_shifts, name='available_shifts'),
    path('shifts/calendar/', views.calendar_shifts, name='calendar_shifts'),
    path('shifts/<int:shift_id>/signup/', views.signup_for_shift, name='signup_for_shift'),
    path('enrollment/<int:enrollment_id>/cancel/', views.cancel_shift, name='cancel_shift'),
    
    # Teams
    path('teams/', views.team_list, name='team_list'),
    path('teams/<int:team_id>/join/', views.join_team, name='join_team'),
    
    # =============================================================================
    # ADMIN URLS - for staff and admin users
    # =============================================================================
    # Main admin dashboard
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    
    # Team management
    path('admin/team/<int:team_id>/', views.team_admin, name='team_admin'),
    path('admin/team/<int:team_id>/jobs/', views.manage_jobs, name='manage_jobs'),
    path('admin/team/<int:team_id>/shifts/', views.manage_shifts, name='manage_shifts'),
    path('admin/team/<int:team_id>/members/', views.team_membership, name='team_membership'),
    
    # Operations
    path('admin/duty-tracker/', views.duty_tracker, name='duty_tracker'),
    path('admin/checkin/', views.checkin_dashboard, name='checkin_dashboard'),
    path('admin/performance/', views.performance_feedback, name='performance_feedback'),
    
    # System administration
    path('admin/custom-fields/', views.custom_fields, name='custom_fields'),
    path('admin/users/', views.user_management, name='user_management'),
    path('admin/users/autocomplete/', views.user_autocomplete, name='user_autocomplete'),
    
    # =============================================================================
    # API URLS - for AJAX/JSON endpoints
    # =============================================================================
    # Calendar data API
    path('api/shifts/calendar/', views.calendar_shifts, name='api_calendar_shifts'),
    path('api/dashboard/stats/', views.dashboard_stats, name='api_dashboard_stats'),
    
    # Autocomplete APIs
    path('api/users/autocomplete/', views.user_autocomplete, name='api_user_autocomplete'),
    
    # Real-time data endpoints could be added here
    # path('api/shifts/current/', views.current_shifts, name='api_current_shifts'),
    # path('api/teams/<int:team_id>/status/', views.team_status, name='api_team_status'),
]