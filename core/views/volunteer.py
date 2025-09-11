"""
Volunteer-facing views for the volunteer management system

This module contains all the views that regular volunteers interact with:
- Dashboard with their shifts and stats
- Shift signup and cancellation  
- Team management and joining
- User profile management

Views are Python functions that take a web request and return a web response.
They handle the business logic between models (data) and templates (HTML).
Decorators like @login_required automatically protect views from unauthorized access.
"""
from datetime import datetime, timedelta
from functools import wraps

# Django core imports
from django.shortcuts import render, redirect, get_object_or_404  # Essential view helpers
from django.contrib.auth.decorators import login_required  # Requires user to be logged in
from django.contrib.auth import login  # For logging users in after signup
from django.contrib import messages  # For displaying success/error messages to users
from django.http import HttpResponse, JsonResponse, HttpResponseForbidden  # Different response types
from django.utils import timezone  # For timezone-aware datetime handling

# Local imports
from ..models import *  # Import all our custom models (User, Shift, Team, etc.)
from ..forms import *   # Import all our custom forms


def home(request):
    """
    Landing page view - the first page visitors see
    
    - request.user contains info about the current user
    - is_authenticated is True if user is logged in, False if anonymous
    - redirect() sends user to a different URL  
    - render() displays an HTML template with optional context data
    """
    # If user is already logged in, send them straight to their dashboard
    if request.user.is_authenticated:
        return redirect('volunteer_dashboard')
    
    # Otherwise show the public landing page
    return render(request, 'home.html')


def signup(request):
    """
    User signup page - handles both displaying the form and processing submissions
    
    - request.method tells us if this is a GET (viewing) or POST (submitting) request
    - Forms in Django handle validation and security automatically
    - messages.success() creates a one-time notification for the user
    - Context dictionary (like {'form': form}) passes data to templates
    """
    # Check if user submitted the signup form
    if request.method == 'POST':
        # Create a form instance with the submitted data
        form = SignupForm(request.POST)
        
        # Validate all the form fields (email format, password strength, etc.)
        if form.is_valid():
            # Save the new user to the database
            user = form.save()
            
            # Log them in automatically (no need to login again)
            login(request, user)
            
            # Show a success message on next page
            messages.success(request, 'Welcome! Your account has been created successfully.')
            
            # Send them to their dashboard
            return redirect('volunteer_dashboard')
    else:
        # GET request - just show an empty form
        form = SignupForm()
    
    # Render the signup template with the form
    return render(request, 'signup.html', {'form': form})


@login_required
def volunteer_dashboard(request):
    """Main dashboard for volunteers"""
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        return render(request, 'volunteer_dashboard.html', {
            'current_event': None, 
            'available_shifts': []
        })
    
    # Get user's participation
    participation = Participation.objects.filter(
        user=request.user, 
        event=current_event
    ).first()
    
    # Get available shifts for user's teams
    user_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).values_list('team_id', flat=True)
    
    # Get upcoming shifts user can sign up for
    now = timezone.now()
    available_shifts = Shift.objects.filter(
        job__team__in=user_teams,
        start_time__gt=now
    ).select_related('job__team').order_by('start_time')[:10]
    
    # Get user's current enrollments
    if participation:
        user_enrollments = Enrollment.objects.filter(
            participation=participation
        ).select_related('shift__job__team').order_by('shift__start_time')
    else:
        user_enrollments = []
    
    # Process shifts for display
    shifts_with_status = []
    enrolled_shift_ids = {e.shift_id for e in user_enrollments}
    
    for shift in available_shifts:
        enrolled = shift.id in enrolled_shift_ids
        enrollment = next((e for e in user_enrollments if e.shift_id == shift.id), None)
        
        shifts_with_status.append({
            'shift': shift,
            'enrolled': enrolled,
            'enrollment': enrollment
        })
    
    # Calculate dashboard stats
    my_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).select_related('team')
    
    total_hours = 0
    if participation:
        completed_enrollments = Enrollment.objects.filter(
            participation=participation,
            status='completed'
        ).select_related('shift')
        
        for enrollment in completed_enrollments:
            if enrollment.shift.start_time and enrollment.shift.end_time:
                duration = enrollment.shift.end_time - enrollment.shift.start_time
                total_hours += duration.total_seconds() / 3600
    
    context = {
        'current_event': current_event,
        'available_shifts': shifts_with_status,
        'my_enrollments': user_enrollments,
        'my_teams': my_teams,
        'participation': participation,
        'total_hours': total_hours,
    }
    
    return render(request, 'volunteer_dashboard.html', context)


@login_required
def dashboard_stats(request):
    """HTMX endpoint to refresh dashboard stats"""
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get user's participation and calculate stats
    participation = None
    my_enrollments = []
    my_teams = []
    total_hours = 0
    
    if current_event:
        participation = Participation.objects.filter(
            user=request.user,
            event=current_event
        ).first()
        
        if participation:
            my_enrollments = Enrollment.objects.filter(
                participation=participation
            ).select_related('shift__job__team').order_by('shift__start_time')
            
            # Calculate total hours
            completed_enrollments = Enrollment.objects.filter(
                participation=participation,
                status='completed'
            ).select_related('shift')
            
            for enrollment in completed_enrollments:
                if enrollment.shift.start_time and enrollment.shift.end_time:
                    duration = enrollment.shift.end_time - enrollment.shift.start_time
                    total_hours += duration.total_seconds() / 3600
    
    my_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).select_related('team')
    
    context = {
        'total_hours': total_hours,
        'my_enrollments': my_enrollments,
        'my_teams': my_teams,
        'participation': participation,
    }
    
    return render(request, 'partials/dashboard_stats.html', context)


@login_required
def available_shifts(request):
    """List of available shifts for signup"""
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        context = {'current_event': None, 'shifts': []}
        return render(request, 'available_shifts.html', context)
    
    # Get user's teams
    user_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).values_list('team_id', flat=True)
    
    # Get available shifts
    now = timezone.now()
    shifts = Shift.objects.filter(
        job__team__in=user_teams,
        start_time__gt=now
    ).select_related('job__team').order_by('start_time')
    
    # Get user's current enrollments for this event
    participation = Participation.objects.filter(
        user=request.user,
        event=current_event
    ).first()
    
    if participation:
        user_enrollments = Enrollment.objects.filter(
            participation=participation
        ).values_list('shift_id', flat=True)
    else:
        user_enrollments = []
    
    # Process shifts for display
    shifts_with_status = []
    for shift in shifts:
        enrolled = shift.id in user_enrollments
        enrollment = None
        
        if enrolled:
            enrollment = Enrollment.objects.filter(
                participation=participation,
                shift=shift
            ).first()
        
        shifts_with_status.append({
            'shift': shift,
            'enrolled': enrolled,
            'enrollment': enrollment
        })
    
    context = {
        'current_event': current_event,
        'shifts': shifts_with_status,
    }
    
    return render(request, 'available_shifts.html', context)


@login_required
def signup_for_shift(request, shift_id):
    """HTMX endpoint to sign up for a shift"""
    shift = get_object_or_404(Shift, id=shift_id)
    
    # Check if user is member of the team
    is_member = TeamMembership.objects.filter(
        user=request.user,
        team=shift.job.team,
        is_approved=True
    ).exists()
    
    if not is_member:
        return HttpResponse(
            '<div class="text-red-600">You must be a member of this team first.</div>',
            status=403
        )
    
    # Check if shift is full
    if shift.is_full:
        return HttpResponse(
            '<div class="text-red-600">This shift is full.</div>',
            status=400
        )
    
    # Get or create participation
    participation, created = Participation.objects.get_or_create(
        user=request.user,
        event=shift.event,
        defaults={'status': 'accepted'}
    )
    
    # Create enrollment
    enrollment, created = Enrollment.objects.get_or_create(
        participation=participation,
        shift=shift,
        defaults={
            'status': 'pending' if shift.job.requires_approval else 'confirmed'
        }
    )
    
    if created:
        return render(request, 'partials/shift_signup.html', {
            'shift': shift, 
            'enrolled': True,
            'enrollment': enrollment
        })
    else:
        return HttpResponse(
            '<div class="text-yellow-600">You are already signed up for this shift.</div>',
            status=400
        )


@login_required
def cancel_shift(request, enrollment_id):
    """HTMX endpoint to cancel shift enrollment"""
    enrollment = get_object_or_404(Enrollment, id=enrollment_id)
    
    # Check user owns this enrollment
    if enrollment.participation.user != request.user:
        return HttpResponse(
            '<div class="text-red-600">Permission denied.</div>',
            status=403
        )
    
    shift = enrollment.shift
    enrollment.delete()
    
    return render(request, 'partials/shift_signup.html', {
        'shift': shift,
        'enrolled': False,
        'enrollment': None
    })


@login_required
def join_team(request, team_id):
    """Request to join a team"""
    team = get_object_or_404(Team, id=team_id)
    
    # Check if already a member or has pending request
    existing = TeamMembership.objects.filter(user=request.user, team=team).first()
    
    if existing:
        if existing.is_approved:
            messages.info(request, f'You are already a member of {team.name}.')
        else:
            messages.info(request, f'Your request to join {team.name} is pending approval.')
    else:
        # Create membership request
        membership = TeamMembership.objects.create(
            user=request.user,
            team=team,
            role='member',
            is_approved=False
        )
        messages.success(request, f'Your request to join {team.name} has been submitted.')
    
    return redirect('team_list')


@login_required
def team_list(request):
    """List of available teams to join"""
    # Get teams the user can see (for their customer)
    available_teams = Team.objects.filter(customer=request.user.customer)
    
    # Get user's current memberships
    user_memberships = TeamMembership.objects.filter(
        user=request.user
    ).select_related('team')
    
    context = {
        'teams': available_teams,
        'my_teams': user_memberships,
    }
    
    return render(request, 'team_list.html', context)


@login_required
def calendar_signup(request):
    """Calendar view for shift signup"""
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get user's team memberships
    my_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).select_related('team')
    
    context = {
        'current_event': current_event,
        'my_teams': my_teams,
    }
    
    return render(request, 'calendar_signup.html', context)


@login_required
def user_profile(request):
    """User profile page"""
    from django.contrib.auth.forms import PasswordChangeForm
    from django.contrib.auth import update_session_auth_hash
    
    # Initialize forms
    form = UserProfileForm(instance=request.user)
    password_form = PasswordChangeForm(request.user)
    
    if request.method == 'POST':
        form_type = request.POST.get('form_type')
        
        if form_type == 'profile':
            form = UserProfileForm(request.POST, instance=request.user)
            if form.is_valid():
                form.save()
                messages.success(request, 'Profile updated successfully.')
                return redirect('user_profile')
        
        elif form_type == 'password':
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully.')
                return redirect('user_profile')
    
    # Get user stats
    my_teams = TeamMembership.objects.filter(user=request.user, is_approved=True)
    my_enrollments = Enrollment.objects.filter(participation__user=request.user)
    
    context = {
        'form': form,
        'password_form': password_form,
        'my_teams': my_teams,
        'my_enrollments': my_enrollments,
    }
    
    return render(request, 'user_profile.html', context)