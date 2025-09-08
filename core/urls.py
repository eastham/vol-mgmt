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
]