from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse, HttpResponseForbidden
from django.views.decorators.http import require_http_methods
from django.db.models import Q, Count
from django.utils import timezone
from datetime import datetime, timedelta
from functools import wraps
from django.contrib.admin.views.decorators import staff_member_required
from .models import *
from .forms import SignUpForm, ParticipationForm


def staff_required(view_func):
    """Decorator to require staff permissions"""
    return staff_member_required(view_func)


def team_admin_required(view_func):
    """Decorator to ensure user is a team admin or lead for the requested team"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        team_id = kwargs.get('team_id')
        if team_id:
            # Check if user is team admin/lead for this team
            is_team_admin = TeamMembership.objects.filter(
                user=request.user,
                team_id=team_id,
                role__in=['lead', 'admin'],
                is_approved=True
            ).exists()
            if not is_team_admin and not request.user.is_staff:
                messages.error(request, 'You do not have permission to access this page.')
                return redirect('volunteer_dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def staff_or_team_admin_required(view_func):
    """Decorator for views that require staff or team admin privileges"""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_staff:
            # Check if user is admin/lead of any team
            is_any_team_admin = TeamMembership.objects.filter(
                user=request.user,
                role__in=['lead', 'admin'],
                is_approved=True
            ).exists()
            if not is_any_team_admin:
                messages.error(request, 'You do not have permission to access this page.')
                return redirect('volunteer_dashboard')
        return view_func(request, *args, **kwargs)
    return _wrapped_view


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


# ===== ADMIN VIEWS =====

@login_required
@staff_or_team_admin_required
def admin_dashboard(request):
    """Main admin dashboard showing teams user can manage"""
    if request.user.is_staff:
        managed_teams = Team.objects.filter(customer=request.user.customer)
    else:
        managed_teams = Team.objects.filter(
            teammembership__user=request.user,
            teammembership__role__in=['lead', 'admin'],
            teammembership__is_approved=True
        )
    
    # Get current event
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get stats for each team
    team_stats = []
    for team in managed_teams:
        if current_event:
            total_shifts = Shift.objects.filter(job__team=team, event=current_event).count()
            staffed_shifts = Shift.objects.filter(
                job__team=team, 
                event=current_event,
                enrollment__isnull=False
            ).distinct().count()
            pending_memberships = TeamMembership.objects.filter(
                team=team,
                is_approved=False
            ).count()
        else:
            total_shifts = staffed_shifts = pending_memberships = 0
            
        team_stats.append({
            'team': team,
            'total_shifts': total_shifts,
            'staffed_shifts': staffed_shifts,
            'pending_memberships': pending_memberships
        })
    
    context = {
        'current_event': current_event,
        'team_stats': team_stats,
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
@team_admin_required
def team_admin(request, team_id):
    """Team administration dashboard"""
    team = get_object_or_404(Team, id=team_id)
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get team stats
    total_members = TeamMembership.objects.filter(team=team, is_approved=True).count()
    pending_members = TeamMembership.objects.filter(team=team, is_approved=False).count()
    total_jobs = Job.objects.filter(team=team).count()
    
    if current_event:
        total_shifts = Shift.objects.filter(job__team=team, event=current_event).count()
        staffed_shifts = Shift.objects.filter(
            job__team=team, 
            event=current_event,
            enrollment__isnull=False
        ).distinct().count()
        unstaffed_shifts = total_shifts - staffed_shifts
    else:
        total_shifts = staffed_shifts = unstaffed_shifts = 0
    
    context = {
        'team': team,
        'current_event': current_event,
        'total_members': total_members,
        'pending_members': pending_members,
        'total_jobs': total_jobs,
        'total_shifts': total_shifts,
        'staffed_shifts': staffed_shifts,
        'unstaffed_shifts': unstaffed_shifts,
    }
    return render(request, 'admin/team_admin.html', context)


@login_required
@team_admin_required
def manage_jobs(request, team_id):
    """Manage jobs for a team"""
    team = get_object_or_404(Team, id=team_id)
    
    if request.method == 'POST':
        # Create or update job
        job_id = request.POST.get('job_id')
        name = request.POST.get('name')
        description = request.POST.get('description')
        requires_approval = request.POST.get('requires_approval') == 'on'
        min_volunteers = request.POST.get('min_volunteers', 1)
        max_volunteers = request.POST.get('max_volunteers', 10)
        
        if job_id:
            job = get_object_or_404(Job, id=job_id, team=team)
            job.name = name
            job.description = description
            job.requires_approval = requires_approval
            job.min_volunteers = int(min_volunteers)
            job.max_volunteers = int(max_volunteers) if max_volunteers else None
            job.save()
            messages.success(request, f'Updated job: {name}')
        else:
            Job.objects.create(
                team=team,
                name=name,
                description=description,
                requires_approval=requires_approval,
                min_volunteers=int(min_volunteers),
                max_volunteers=int(max_volunteers) if max_volunteers else None
            )
            messages.success(request, f'Created job: {name}')
        
        return redirect('manage_jobs', team_id=team_id)
    
    jobs = Job.objects.filter(team=team).order_by('name')
    context = {
        'team': team,
        'jobs': jobs,
    }
    return render(request, 'admin/manage_jobs.html', context)


@login_required
@team_admin_required
def manage_shifts(request, team_id):
    """Manage shifts for a team with calendar interface"""
    team = get_object_or_404(Team, id=team_id)
    current_event = Event.objects.filter(is_active=True).first()
    
    if request.method == 'POST':
        # Create or update shift
        job_id = request.POST.get('job_id')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')
        location = request.POST.get('location')
        notes = request.POST.get('notes')
        
        if job_id and start_time and end_time and current_event:
            job = get_object_or_404(Job, id=job_id, team=team)
            Shift.objects.create(
                job=job,
                event=current_event,
                start_time=start_time,
                end_time=end_time,
                location=location,
                notes=notes
            )
            messages.success(request, f'Created shift for {job.name}')
        
        return redirect('manage_shifts', team_id=team_id)
    
    jobs = Job.objects.filter(team=team).order_by('name')
    context = {
        'team': team,
        'current_event': current_event,
        'jobs': jobs,
    }
    return render(request, 'admin/manage_shifts.html', context)


@login_required
@staff_or_team_admin_required
def duty_tracker(request):
    """Show who is currently on duty across all teams"""
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        context = {'current_event': None, 'current_shifts': []}
        return render(request, 'admin/duty_tracker.html', context)
    
    # Get currently active shifts (started but not ended)
    now = timezone.now()
    current_shifts = Shift.objects.filter(
        event=current_event,
        start_time__lte=now,
        end_time__gt=now
    ).select_related('job__team').prefetch_related('enrollment_set__participation__user')
    
    # Filter by teams user can manage if not staff
    if not request.user.is_staff:
        managed_teams = Team.objects.filter(
            teammembership__user=request.user,
            teammembership__role__in=['lead', 'admin'],
            teammembership__is_approved=True
        )
        current_shifts = current_shifts.filter(job__team__in=managed_teams)
    
    # Get who's checked in for each shift
    shifts_with_volunteers = []
    total_volunteers = 0
    for shift in current_shifts:
        checked_in_enrollments = shift.enrollment_set.filter(status='checked_in')
        volunteers = [e.participation.user for e in checked_in_enrollments]
        volunteer_count = len(volunteers)
        total_volunteers += volunteer_count
        
        shifts_with_volunteers.append({
            'shift': shift,
            'volunteers': volunteers,
            'volunteer_count': volunteer_count
        })
    
    context = {
        'current_event': current_event,
        'shifts_with_volunteers': shifts_with_volunteers,
        'total_volunteers': total_volunteers,
    }
    return render(request, 'admin/duty_tracker.html', context)


@login_required
@staff_or_team_admin_required
def checkin_dashboard(request):
    """Dashboard for checking volunteers in/out of shifts"""
    current_event = Event.objects.filter(is_active=True).first()
    if not current_event:
        context = {'current_event': None, 'upcoming_shifts': []}
        return render(request, 'admin/checkin_dashboard.html', context)
    
    # Get shifts that allow check-in (1 hour before start through end)
    now = timezone.now()
    early_checkin_window = now + timedelta(hours=1)  # Allow checkin up to 1 hour before start
    upcoming_window = now + timedelta(hours=2)       # Show shifts starting in next 2 hours
    
    upcoming_shifts = Shift.objects.filter(
        start_time__lte=early_checkin_window,      # Starting within 1 hour (allow early checkin)
        end_time__gt=now                           # Not already ended
    ).select_related('job__team').prefetch_related('enrollment_set__participation__user')
    
    # Filter by teams user can manage if not staff
    if not request.user.is_staff:
        managed_teams = Team.objects.filter(
            teammembership__user=request.user,
            teammembership__role__in=['lead', 'admin'],
            teammembership__is_approved=True
        )
        upcoming_shifts = upcoming_shifts.filter(job__team__in=managed_teams)
    
    # Process check-in/check-out actions
    if request.method == 'POST':
        action = request.POST.get('action')
        enrollment_id = request.POST.get('enrollment_id')
        
        if enrollment_id:
            enrollment = get_object_or_404(Enrollment, id=enrollment_id)
            
            if action == 'checkin':
                enrollment.check_in()
                messages.success(request, f'Checked in {enrollment.participation.user.get_full_name() or enrollment.participation.user.username}')
            elif action == 'checkout':
                enrollment.check_out()
                messages.success(request, f'Checked out {enrollment.participation.user.get_full_name() or enrollment.participation.user.username}')
        
        return redirect('checkin_dashboard')
    
    # Get enrollments for upcoming shifts
    shifts_with_enrollments = []
    for shift in upcoming_shifts:
        enrollments = shift.enrollment_set.select_related('participation__user').order_by('participation__user__first_name')
        shifts_with_enrollments.append({
            'shift': shift,
            'enrollments': enrollments
        })
    
    context = {
        'current_event': current_event,
        'shifts_with_enrollments': shifts_with_enrollments,
    }
    return render(request, 'admin/checkin_dashboard.html', context)


@staff_or_team_admin_required
def performance_feedback(request):
    """Simple performance feedback interface for team admins"""
    current_event = Event.objects.filter(is_active=True).first()
    
    if not current_event:
        return render(request, 'admin/performance_feedback.html', {
            'current_event': None,
        })
    
    # Get teams the user can manage
    if request.user.is_staff:
        admin_teams = Team.objects.all()
    else:
        admin_team_ids = TeamMembership.objects.filter(
            user=request.user,
            role__in=['lead', 'admin'],
            is_approved=True
        ).values_list('team_id', flat=True)
        admin_teams = Team.objects.filter(id__in=admin_team_ids)
    
    selected_team_id = request.GET.get('team_id')
    selected_team = None
    enrollments = []
    
    if selected_team_id:
        try:
            selected_team = admin_teams.get(id=selected_team_id)
            # Get enrollments for this team in the current event with performance data
            enrollments = Enrollment.objects.filter(
                shift__job__team=selected_team,
                shift__event=current_event,
                status__in=['checked_in', 'completed', 'no_show']
            ).select_related(
                'participation__user', 'shift__job'
            ).order_by('-shift__start_time', 'participation__user__last_name')
        except Team.DoesNotExist:
            selected_team_id = None
    
    if request.method == 'POST':
        enrollment_id = request.POST.get('enrollment_id')
        performance_notes = request.POST.get('performance_notes', '').strip()
        
        if enrollment_id:
            try:
                enrollment = Enrollment.objects.get(
                    id=enrollment_id,
                    shift__job__team__in=admin_teams
                )
                enrollment.performance_notes = performance_notes
                enrollment.save()
                return redirect(f"{request.path}?team_id={selected_team_id}")
            except Enrollment.DoesNotExist:
                pass
    
    return render(request, 'admin/performance_feedback.html', {
        'admin_teams': admin_teams,
        'selected_team': selected_team,
        'selected_team_id': selected_team_id,
        'enrollments': enrollments,
        'current_event': current_event,
    })


@staff_or_team_admin_required
def team_membership(request, team_id):
    """Team membership management interface"""
    team = get_object_or_404(Team, id=team_id)
    
    # Check if user can manage this team
    if not request.user.is_staff:
        admin_teams = TeamMembership.objects.filter(
            user=request.user,
            role__in=['lead', 'admin'],
            is_approved=True
        ).values_list('team_id', flat=True)
        
        if team_id not in admin_teams:
            return HttpResponseForbidden("You don't have permission to manage this team.")
    
    # Get all memberships for this team
    memberships = TeamMembership.objects.filter(
        team=team
    ).select_related('user').order_by('is_approved', '-joined_at')
    
    if request.method == 'POST':
        membership_id = request.POST.get('membership_id')
        action = request.POST.get('action')
        
        if membership_id and action:
            try:
                membership = TeamMembership.objects.get(
                    id=membership_id, 
                    team=team
                )
                
                if action == 'approve':
                    membership.is_approved = True
                    membership.save()
                elif action == 'reject' or action == 'remove':
                    membership.delete()
                elif action == 'promote':
                    membership.role = 'lead'
                    membership.save()
                elif action == 'demote':
                    membership.role = 'member'
                    membership.save()
                
                return redirect('team_membership', team_id=team_id)
            except TeamMembership.DoesNotExist:
                pass
    
    return render(request, 'admin/team_membership.html', {
        'team': team,
        'memberships': memberships,
    })


@staff_required
def custom_fields(request):
    """Custom field management interface for staff"""
    from django.contrib.contenttypes.models import ContentType
    from .models import CustomFieldDefinition, User, Participation
    
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get available content types that support custom fields
    content_types = ContentType.objects.filter(
        model__in=['user', 'participation']
    ).order_by('model')
    
    # Get existing custom fields
    custom_fields = CustomFieldDefinition.objects.filter(
        customer_id=1  # Assuming single customer for now
    ).select_related('target_model', 'event').order_by('target_model', 'field_name')
    
    if request.method == 'POST':
        field_name = request.POST.get('field_name', '').strip()
        field_label = request.POST.get('field_label', '').strip()
        field_type = request.POST.get('field_type')
        target_model_id = request.POST.get('target_model')
        choices_text = request.POST.get('choices', '').strip()
        is_required = request.POST.get('is_required') == 'on'
        event_specific = request.POST.get('event_specific') == 'on'
        
        # New LLM-friendly fields
        description = request.POST.get('description', '').strip()
        usage_context = request.POST.get('usage_context', '').strip()
        category = request.POST.get('category', 'other')
        example_values = request.POST.get('example_values', '').strip()
        
        if field_name and field_label and field_type and target_model_id:
            try:
                target_model = ContentType.objects.get(id=target_model_id)
                
                # Parse choices for choice fields
                choices = []
                if field_type == 'choice' and choices_text:
                    choices = [choice.strip() for choice in choices_text.split('\n') if choice.strip()]
                
                CustomFieldDefinition.objects.create(
                    customer_id=1,  # Assuming single customer
                    event=current_event if event_specific else None,
                    target_model=target_model,
                    field_name=field_name,
                    field_label=field_label,
                    field_type=field_type,
                    choices=choices,
                    is_required=is_required,
                    description=description,
                    usage_context=usage_context,
                    category=category,
                    example_values=example_values
                )
                
                return redirect('custom_fields')
            except (ContentType.DoesNotExist, Exception):
                pass
    
    return render(request, 'admin/custom_fields.html', {
        'custom_fields': custom_fields,
        'content_types': content_types,
        'current_event': current_event,
    })


@staff_required
def user_management(request):
    """User management interface for staff"""
    from django.db.models import Q, Count
    from django.contrib.auth import get_user_model
    
    User = get_user_model()
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get search and filter parameters
    search = request.GET.get('search', '').strip()
    team_filter = request.GET.get('team', '')
    status_filter = request.GET.get('status', '')
    
    # Base queryset with annotations
    users = User.objects.annotate(
        team_count=Count('teammembership'),
        participation_count=Count('participation'),
        enrollment_count=Count('participation__enrollment')
    ).prefetch_related(
        'teammembership_set__team',
        'participation_set__event'
    )
    
    # Apply search filter
    if search:
        users = users.filter(
            Q(username__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(email__icontains=search) |
            Q(playa_name__icontains=search)
        )
    
    # Apply team filter
    if team_filter:
        try:
            team_id = int(team_filter)
            users = users.filter(teammembership__team_id=team_id)
        except ValueError:
            pass
    
    # Apply status filter
    if status_filter == 'staff':
        users = users.filter(is_staff=True)
    elif status_filter == 'active':
        users = users.filter(is_active=True, is_staff=False)
    elif status_filter == 'inactive':
        users = users.filter(is_active=False)
    elif status_filter == 'no_teams':
        users = users.filter(team_count=0)
    
    # Order by recent activity
    users = users.order_by('-last_login', '-date_joined')
    
    # Get teams for filter dropdown
    teams = Team.objects.all().order_by('name')
    
    # Handle user actions
    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        action = request.POST.get('action')
        
        if user_id and action:
            try:
                user = User.objects.get(id=user_id)
                
                if action == 'activate':
                    user.is_active = True
                    user.save()
                elif action == 'deactivate':
                    user.is_active = False
                    user.save()
                elif action == 'make_staff':
                    user.is_staff = True
                    user.save()
                elif action == 'remove_staff':
                    user.is_staff = False
                    user.save()
                elif action == 'reset_password':
                    # Set a temporary password that must be changed
                    from django.contrib.auth import get_user_model
                    temp_password = User.objects.make_random_password(length=12)
                    user.set_password(temp_password)
                    user.save()
                    # In a real app, you'd email this to the user
                    messages.success(request, f'Password reset for {user.username}. Temporary password: {temp_password}')
                
                return redirect(f"{request.path}?{request.GET.urlencode()}")
            except User.DoesNotExist:
                pass
    
    # Pagination
    from django.core.paginator import Paginator
    paginator = Paginator(users, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    return render(request, 'admin/user_management.html', {
        'page_obj': page_obj,
        'teams': teams,
        'current_event': current_event,
        'search': search,
        'team_filter': team_filter,
        'status_filter': status_filter,
    })


@login_required
def user_profile(request):
    """User profile and password change interface"""
    from django.contrib.auth.forms import PasswordChangeForm
    from django.contrib.auth import update_session_auth_hash
    
    password_form = None
    profile_success = False
    password_success = False
    
    if request.method == 'POST':
        if 'change_password' in request.POST:
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)  # Keep user logged in
                password_success = True
                messages.success(request, 'Your password has been changed successfully.')
        else:
            # Handle profile update
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()
            email = request.POST.get('email', '').strip()
            playa_name = request.POST.get('playa_name', '').strip()
            phone = request.POST.get('phone', '').strip()
            emergency_contact = request.POST.get('emergency_contact', '').strip()
            
            if email:  # Basic validation
                request.user.first_name = first_name
                request.user.last_name = last_name
                request.user.email = email
                request.user.playa_name = playa_name
                request.user.phone = phone
                request.user.emergency_contact = emergency_contact
                request.user.save()
                
                profile_success = True
                messages.success(request, 'Your profile has been updated successfully.')
    
    if password_form is None:
        password_form = PasswordChangeForm(request.user)
    
    # Get user's team memberships and enrollments
    team_memberships = TeamMembership.objects.filter(
        user=request.user
    ).select_related('team').order_by('team__name')
    
    recent_enrollments = Enrollment.objects.filter(
        participation__user=request.user
    ).select_related('shift__job__team', 'shift__event').order_by('-created_at')[:10]
    
    return render(request, 'user_profile.html', {
        'user': request.user,
        'password_form': password_form,
        'team_memberships': team_memberships,
        'recent_enrollments': recent_enrollments,
        'profile_success': profile_success,
        'password_success': password_success,
    })