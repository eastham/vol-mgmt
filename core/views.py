from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count
from django.utils import timezone
from datetime import datetime, timedelta
from .models import *
from .forms import SignUpForm, ParticipationForm


def home(request):
    """Landing page with basic info and signup/login links"""
    context = {
        'upcoming_events': Event.objects.filter(
            is_active=True,
            start_date__gte=timezone.now().date()
        )[:3]
    }
    return render(request, 'home.html', context)


def signup(request):
    """User registration view"""
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password1')
            user = authenticate(username=username, password=password)
            login(request, user)
            messages.success(request, 'Welcome! Your account has been created.')
            return redirect('volunteer_dashboard')
    else:
        form = SignUpForm()
    return render(request, 'signup.html', {'form': form})


@login_required
def volunteer_dashboard(request):
    """Main dashboard for volunteers to see and manage their shifts"""
    # Get or create current event participation
    current_event = Event.objects.filter(
        is_active=True,
        start_date__lte=timezone.now().date() + timedelta(days=30),
        end_date__gte=timezone.now().date()
    ).first()
    
    participation = None
    my_enrollments = []
    available_shifts = []
    my_teams = []
    
    if current_event:
        participation, created = Participation.objects.get_or_create(
            user=request.user,
            event=current_event,
            defaults={'status': 'accepted'}
        )
        
        # Get user's enrollments
        my_enrollments = Enrollment.objects.filter(
            participation=participation
        ).select_related('shift__job__team').order_by('shift__start_time')
        
        # Get available shifts for teams user belongs to
        my_teams = TeamMembership.objects.filter(
            user=request.user,
            is_approved=True
        ).select_related('team')
        
        team_ids = my_teams.values_list('team_id', flat=True)
        
        # Get shifts that user hasn't signed up for
        enrolled_shift_ids = my_enrollments.values_list('shift_id', flat=True)
        available_shifts = Shift.objects.filter(
            event=current_event,
            job__team__in=team_ids,
            start_time__gte=timezone.now()
        ).exclude(
            id__in=enrolled_shift_ids
        ).select_related('job__team').order_by('start_time')[:20]
    
    context = {
        'current_event': current_event,
        'participation': participation,
        'my_enrollments': my_enrollments,
        'available_shifts': available_shifts,
        'my_teams': my_teams,
        'total_hours': sum(e.shift.duration_hours for e in my_enrollments),
    }
    return render(request, 'volunteer_dashboard.html', context)


@login_required
@require_http_methods(['GET'])
def available_shifts(request):
    """HTMX endpoint to get available shifts, with optional filtering"""
    team_id = request.GET.get('team_id')
    date_filter = request.GET.get('date')
    
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        return HttpResponse('<div class="text-gray-500">No active event</div>')
    
    # Get user's teams
    user_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).values_list('team_id', flat=True)
    
    # Base query
    shifts = Shift.objects.filter(
        event=current_event,
        job__team__in=user_teams,
        start_time__gte=timezone.now()
    )
    
    # Apply filters
    if team_id:
        shifts = shifts.filter(job__team_id=team_id)
    
    if date_filter:
        try:
            filter_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
            shifts = shifts.filter(start_time__date=filter_date)
        except ValueError:
            pass
    
    # Exclude already enrolled shifts
    participation = Participation.objects.filter(
        user=request.user,
        event=current_event
    ).first()
    
    if participation:
        enrolled_shifts = Enrollment.objects.filter(
            participation=participation
        ).values_list('shift_id', flat=True)
        shifts = shifts.exclude(id__in=enrolled_shifts)
    
    shifts = shifts.select_related('job__team').order_by('start_time')[:20]
    
    return render(request, 'partials/shift_list.html', {'shifts': shifts})


@login_required
@require_http_methods(['POST'])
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
        status_msg = 'pending approval' if shift.job.requires_approval else 'confirmed'
        messages.success(request, f'Successfully signed up for {shift.job.name} - {status_msg}')
        # Return updated shift card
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
@require_http_methods(['POST'])
def cancel_shift(request, enrollment_id):
    """HTMX endpoint to cancel a shift enrollment"""
    enrollment = get_object_or_404(Enrollment, id=enrollment_id, participation__user=request.user)
    
    # Don't allow cancellation if already checked in
    if enrollment.status in ['checked_in', 'completed']:
        return HttpResponse(
            '<div class="text-red-600">Cannot cancel a shift you\'ve already checked into.</div>',
            status=400
        )
    
    shift = enrollment.shift
    enrollment.delete()
    messages.success(request, f'Cancelled enrollment for {shift.job.name}')
    
    # Return updated shift card
    return render(request, 'partials/shift_signup.html', {
        'shift': shift,
        'enrolled': False
    })


@login_required
@require_http_methods(['POST'])
def join_team(request, team_id):
    """Join a team (if it doesn't require application)"""
    team = get_object_or_404(Team, id=team_id)
    
    membership, created = TeamMembership.objects.get_or_create(
        user=request.user,
        team=team,
        defaults={
            'is_approved': not team.requires_application,
            'role': 'member'
        }
    )
    
    if created:
        if team.requires_application:
            messages.info(request, f'Your application to join {team.name} has been submitted.')
        else:
            messages.success(request, f'You have joined {team.name}!')
    else:
        messages.info(request, f'You are already a member of {team.name}.')
    
    return redirect('volunteer_dashboard')


@login_required
def team_list(request):
    """View all teams and allow joining"""
    # Get teams for current customer (TODO: implement customer selection)
    teams = Team.objects.all().annotate(
        member_count=Count('teammembership')
    )
    
    # Check which teams user is already in
    user_teams = TeamMembership.objects.filter(
        user=request.user
    ).values_list('team_id', flat=True)
    
    context = {
        'teams': teams,
        'user_teams': user_teams,
    }
    return render(request, 'team_list.html', context)


@login_required
def calendar_signup(request):
    """Calendar view for shift signups"""
    # Get current event
    current_event = Event.objects.filter(
        is_active=True,
        start_date__lte=timezone.now().date() + timedelta(days=30),
        end_date__gte=timezone.now().date()
    ).first()
    
    # Get user's teams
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
@require_http_methods(['GET'])
def calendar_shifts(request):
    """API endpoint for calendar shift data"""
    team_id = request.GET.get('team_id')
    start_date = request.GET.get('start')
    end_date = request.GET.get('end')
    
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        return JsonResponse({'shifts': []})
    
    # Get user's teams
    user_teams = TeamMembership.objects.filter(
        user=request.user,
        is_approved=True
    ).values_list('team_id', flat=True)
    
    # Base query for shifts
    shifts = Shift.objects.filter(
        event=current_event,
        job__team__in=user_teams
    ).select_related('job__team')
    
    # Apply date filters if provided
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            shifts = shifts.filter(start_time__gte=start_dt)
        except ValueError:
            pass
    
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            shifts = shifts.filter(start_time__lt=end_dt)
        except ValueError:
            pass
    
    # Apply team filter if provided
    if team_id:
        shifts = shifts.filter(job__team_id=team_id)
    
    # Get user's participation and enrollments
    participation = Participation.objects.filter(
        user=request.user,
        event=current_event
    ).first()
    
    enrolled_shifts = {}
    if participation:
        enrollments = Enrollment.objects.filter(
            participation=participation
        ).select_related('shift')
        enrolled_shifts = {e.shift_id: e for e in enrollments}
    
    # Build response data
    shifts_data = []
    for shift in shifts:
        enrollment = enrolled_shifts.get(shift.id)
        is_enrolled = enrollment is not None
        
        shift_data = {
            'id': shift.id,
            'job_name': shift.job.name,
            'team_name': shift.job.team.name,
            'start_datetime': shift.start_time.isoformat(),
            'end_datetime': shift.end_time.isoformat(),
            'location': shift.location or '',
            'enrollment_count': shift.enrollment_count,
            'max_volunteers': shift.job.max_volunteers,
            'is_full': shift.is_full,
            'is_enrolled': is_enrolled,
            'enrollment_id': enrollment.id if enrollment else None,
            'requires_approval': shift.job.requires_approval,
        }
        shifts_data.append(shift_data)
    
    return JsonResponse({'shifts': shifts_data})