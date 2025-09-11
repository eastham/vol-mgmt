"""
Admin views for the volunteer management system
"""
from datetime import datetime, timedelta
from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse, HttpResponseForbidden
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from django.urls import reverse

from ..models import *


def staff_required(view_func):
    """Decorator to require staff permissions"""
    return staff_member_required(view_func)


def team_admin_required(view_func):
    """Decorator to require team admin or staff permissions"""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return view_func(request, *args, **kwargs)
        
        # For team-specific views, check if user is team admin
        team_id = kwargs.get('team_id')
        if team_id:
            is_team_admin = TeamMembership.objects.filter(
                user=request.user,
                team_id=team_id,
                role__in=['lead', 'admin'],
                is_approved=True
            ).exists()
            
            if is_team_admin:
                return view_func(request, *args, **kwargs)
        
        return HttpResponseForbidden("You don't have permission to access this page.")
    
    return login_required(wrapper)


def staff_or_team_admin_required(view_func):
    """Decorator for views accessible to staff or any team admin"""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return view_func(request, *args, **kwargs)
        
        # Check if user is admin of any team
        is_team_admin = TeamMembership.objects.filter(
            user=request.user,
            role__in=['lead', 'admin'],
            is_approved=True
        ).exists()
        
        if is_team_admin:
            return view_func(request, *args, **kwargs)
        
        return HttpResponseForbidden("You don't have permission to access this page.")
    
    return login_required(wrapper)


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
            
            total_members = TeamMembership.objects.filter(team=team, is_approved=True).count()
            pending_members = TeamMembership.objects.filter(team=team, is_approved=False).count()
            total_jobs = Job.objects.filter(team=team).count()
            
            team_stats.append({
                'team': team,
                'total_shifts': total_shifts,
                'staffed_shifts': staffed_shifts,
                'unstaffed_shifts': total_shifts - staffed_shifts,
                'total_members': total_members,
                'pending_members': pending_members,
                'total_jobs': total_jobs,
            })
        else:
            team_stats.append({
                'team': team,
                'total_shifts': 0,
                'staffed_shifts': 0,
                'unstaffed_shifts': 0,
                'total_members': TeamMembership.objects.filter(team=team, is_approved=True).count(),
                'pending_members': TeamMembership.objects.filter(team=team, is_approved=False).count(),
                'total_jobs': Job.objects.filter(team=team).count(),
            })
    
    context = {
        'current_event': current_event,
        'team_stats': team_stats,
    }
    
    return render(request, 'admin/dashboard.html', context)


@login_required
@team_admin_required
def team_admin(request, team_id):
    """Team administration page"""
    team = get_object_or_404(Team, id=team_id)
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get team stats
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
    
    total_members = TeamMembership.objects.filter(team=team, is_approved=True).count()
    pending_members = TeamMembership.objects.filter(team=team, is_approved=False).count()
    total_jobs = Job.objects.filter(team=team).count()
    
    # Build team actions for action grid
    team_actions = [
        {
            'url': reverse('checkin_dashboard'),
            'title': 'Check In/Out',
            'subtitle': 'Manage attendance',
            'color': 'success',
            'icon': '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>'
        },
        {
            'url': reverse('duty_tracker'),
            'title': "Who's On Duty",
            'subtitle': 'Current shifts',
            'color': 'info',
            'icon': '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"></path><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"></path>'
        },
        {
            'url': reverse('calendar_signup'),
            'title': 'View Calendar',
            'subtitle': 'See all shifts',
            'color': 'secondary',
            'icon': '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"></path>'
        },
        {
            'url': reverse('team_membership', args=[team.id]),
            'title': 'Team Members',
            'subtitle': 'Manage membership',
            'color': 'warning',
            'icon': '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 515.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"></path>'
        }
    ]

    context = {
        'team': team,
        'current_event': current_event,
        'total_shifts': total_shifts,
        'staffed_shifts': staffed_shifts,
        'unstaffed_shifts': unstaffed_shifts,
        'total_members': total_members,
        'pending_members': pending_members,
        'total_jobs': total_jobs,
        'team_actions': team_actions,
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
        min_volunteers = request.POST.get('min_volunteers')
        max_volunteers = request.POST.get('max_volunteers')
        requires_approval = request.POST.get('requires_approval') == 'on'
        
        if job_id:
            # Update existing job
            job = get_object_or_404(Job, id=job_id, team=team)
            job.name = name
            job.description = description
            job.min_volunteers = int(min_volunteers)
            job.max_volunteers = int(max_volunteers) if max_volunteers else None
            job.requires_approval = requires_approval
            job.save()
            messages.success(request, f'Job "{name}" updated successfully.')
        else:
            # Create new job
            Job.objects.create(
                team=team,
                name=name,
                description=description,
                min_volunteers=int(min_volunteers),
                max_volunteers=int(max_volunteers) if max_volunteers else None,
                requires_approval=requires_approval
            )
            messages.success(request, f'Job "{name}" created successfully.')
        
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
        # Create shift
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
            messages.success(request, f'Shift created successfully.')
        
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
    """Show who is currently on duty"""
    current_event = Event.objects.filter(is_active=True).first()
    now = timezone.now()
    
    if current_event:
        # Get currently active shifts
        active_shifts = Shift.objects.filter(
            event=current_event,
            start_time__lte=now,
            end_time__gt=now
        ).select_related('job__team')
        
        # Get shifts with checked-in volunteers
        shifts_with_volunteers = []
        total_volunteers = 0
        
        for shift in active_shifts:
            checked_in_enrollments = Enrollment.objects.filter(
                shift=shift,
                status='checked_in'
            ).select_related('participation__user')
            
            volunteers = [e.participation.user for e in checked_in_enrollments]
            volunteer_count = len(volunteers)
            total_volunteers += volunteer_count
            
            if volunteer_count > 0:
                shifts_with_volunteers.append({
                    'shift': shift,
                    'volunteers': volunteers,
                    'volunteer_count': volunteer_count,
                })
    else:
        shifts_with_volunteers = []
        total_volunteers = 0
    
    context = {
        'current_event': current_event,
        'shifts_with_volunteers': shifts_with_volunteers,
        'total_volunteers': total_volunteers,
        'now': now,
    }
    
    return render(request, 'admin/duty_tracker.html', context)


@login_required
@staff_or_team_admin_required
def checkin_dashboard(request):
    """Dashboard for checking volunteers in/out of shifts"""
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get shifts that allow check-in (1 hour before start through end)
    now = timezone.now()
    early_checkin_window = now + timedelta(hours=1)  # Allow checkin up to 1 hour before start
    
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
            try:
                enrollment = Enrollment.objects.get(id=enrollment_id)
                
                if action == 'checkin':
                    enrollment.status = 'checked_in'
                    enrollment.checked_in_at = timezone.now()
                    enrollment.save()
                    messages.success(request, f'Checked in {enrollment.participation.user.get_full_name() or enrollment.participation.user.username}')
                
                elif action == 'checkout':
                    enrollment.status = 'completed'
                    enrollment.checked_out_at = timezone.now()
                    enrollment.save()
                    messages.success(request, f'Checked out {enrollment.participation.user.get_full_name() or enrollment.participation.user.username}')
                
            except Enrollment.DoesNotExist:
                messages.error(request, 'Enrollment not found')
        
        return redirect('checkin_dashboard')
    
    # Organize shifts with enrollment data
    shifts_with_enrollments = []
    for shift in upcoming_shifts:
        enrollments = list(shift.enrollment_set.all())
        shifts_with_enrollments.append({
            'shift': shift,
            'enrollments': enrollments,
            'enrollment_count': len(enrollments),
        })
    
    context = {
        'current_event': current_event,
        'upcoming_shifts': shifts_with_enrollments,
        'shifts_with_enrollments': shifts_with_enrollments,  # Template expects this name
    }
    
    return render(request, 'admin/checkin_dashboard.html', context)


@login_required
@staff_or_team_admin_required  
def performance_feedback(request):
    """Performance feedback and ratings"""
    # Get teams user can manage
    if request.user.is_staff:
        managed_teams = Team.objects.filter(customer=request.user.customer)
    else:
        managed_teams = Team.objects.filter(
            teammembership__user=request.user,
            teammembership__role__in=['lead', 'admin'],
            teammembership__is_approved=True
        )
    
    current_event = Event.objects.filter(is_active=True).first()
    
    # Get completed enrollments that need feedback
    completed_enrollments = Enrollment.objects.filter(
        shift__job__team__in=managed_teams,
        status='completed'
    ).select_related(
        'participation__user',
        'shift__job__team'
    ).order_by('-checked_out_at')
    
    context = {
        'current_event': current_event,
        'enrollments': completed_enrollments,
        'managed_teams': managed_teams,
    }
    
    return render(request, 'admin/performance_feedback.html', context)


@login_required
@team_admin_required
def team_membership(request, team_id):
    """Manage team membership requests"""
    team = get_object_or_404(Team, id=team_id)
    
    if request.method == 'POST':
        membership_id = request.POST.get('membership_id')
        action = request.POST.get('action')
        
        if membership_id and action:
            try:
                membership = TeamMembership.objects.get(id=membership_id, team=team)
                
                if action == 'approve':
                    membership.is_approved = True
                    membership.save()
                    messages.success(request, f'Approved {membership.user.get_full_name() or membership.user.username}')
                
                elif action == 'reject' or action == 'remove':
                    membership.delete()
                    action_word = 'Rejected' if action == 'reject' else 'Removed'
                    messages.success(request, f'{action_word} {membership.user.get_full_name() or membership.user.username}')
                
            except TeamMembership.DoesNotExist:
                messages.error(request, 'Membership not found')
        
        return redirect('team_membership', team_id=team_id)
    
    # Get all memberships for this team
    pending_memberships = TeamMembership.objects.filter(team=team, is_approved=False)
    approved_memberships = TeamMembership.objects.filter(team=team, is_approved=True)
    
    context = {
        'team': team,
        'pending_memberships': pending_memberships,
        'approved_memberships': approved_memberships,
    }
    
    return render(request, 'admin/team_membership.html', context)


@login_required
@staff_required
def custom_fields(request):
    """Manage custom field definitions"""
    from django.contrib.contenttypes.models import ContentType
    from ..models import CustomFieldDefinition
    
    current_event = Event.objects.filter(is_active=True).first()
    
    if request.method == 'POST':
        # Handle form submission for creating/updating custom fields
        action = request.POST.get('action')
        
        if action == 'create':
            field_name = request.POST.get('field_name')
            field_type = request.POST.get('field_type')
            description = request.POST.get('description', '')
            content_type_id = request.POST.get('content_type')
            is_required = request.POST.get('is_required') == 'on'
            
            if field_name and field_type and content_type_id:
                try:
                    content_type = ContentType.objects.get(id=content_type_id)
                    
                    CustomFieldDefinition.objects.create(
                        name=field_name,
                        field_type=field_type,
                        description=description,
                        content_type=content_type,
                        is_required=is_required,
                        created_by=request.user
                    )
                    messages.success(request, f'Custom field "{field_name}" created successfully.')
                except ContentType.DoesNotExist:
                    messages.error(request, 'Invalid content type selected.')
                except Exception as e:
                    messages.error(request, f'Error creating custom field: {str(e)}')
            else:
                messages.error(request, 'Please fill in all required fields.')
        
        elif action == 'delete':
            field_id = request.POST.get('field_id')
            if field_id:
                try:
                    field = CustomFieldDefinition.objects.get(id=field_id)
                    field.delete()
                    messages.success(request, f'Custom field "{field.name}" deleted successfully.')
                except CustomFieldDefinition.DoesNotExist:
                    messages.error(request, 'Custom field not found.')
        
        return redirect('custom_fields')
    
    # Get existing custom fields
    custom_fields = CustomFieldDefinition.objects.all().order_by('field_name')
    
    # Get available content types for the dropdown
    from django.contrib.auth import get_user_model
    User = get_user_model()
    
    available_content_types = ContentType.objects.filter(
        model__in=['user', 'participation', 'enrollment']
    ).order_by('model')
    
    context = {
        'custom_fields': custom_fields,
        'available_content_types': available_content_types,
        'field_type_choices': CustomFieldDefinition.FIELD_TYPE_CHOICES,
        'current_event': current_event,
    }
    
    return render(request, 'admin/custom_fields.html', context)


@login_required
@staff_required
def user_management(request):
    """User management interface"""
    from django.db.models import Q, Count
    from django.contrib.auth import get_user_model
    from django.core.paginator import Paginator
    
    User = get_user_model()
    current_event = Event.objects.filter(is_active=True).first()
    
    # Handle search and filtering
    search_query = request.GET.get('search', '')
    team_filter = request.GET.get('team', '')
    status_filter = request.GET.get('status', '')
    
    # Base queryset
    users = User.objects.all().select_related('customer')
    
    # Apply search
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(playa_name__icontains=search_query)
        )
    
    # Apply team filter
    if team_filter:
        try:
            team_id = int(team_filter)
            users = users.filter(
                teammembership__team_id=team_id,
                teammembership__is_approved=True
            ).distinct()
        except (ValueError, TypeError):
            pass
    
    # Apply status filter
    if status_filter == 'staff':
        users = users.filter(is_staff=True)
    elif status_filter == 'active' and current_event:
        users = users.filter(participation__event=current_event).distinct()
    
    # Add annotations
    users = users.annotate(
        team_count=Count('teammembership', filter=Q(teammembership__is_approved=True)),
        enrollment_count=Count('participation__enrollment', filter=Q(participation__event=current_event)) if current_event else Count('participation__enrollment', filter=Q(id__lt=0))
    ).order_by('-date_joined')
    
    # Pagination
    paginator = Paginator(users, 25)
    page = request.GET.get('page')
    users_page = paginator.get_page(page)
    
    # Get teams for filter dropdown
    teams = Team.objects.all().order_by('name')
    
    # Handle POST actions
    if request.method == 'POST':
        action = request.POST.get('action')
        user_id = request.POST.get('user_id')
        
        if action and user_id:
            try:
                user = User.objects.get(id=user_id)
                
                if action == 'toggle_staff':
                    user.is_staff = not user.is_staff
                    user.save()
                    status = 'granted' if user.is_staff else 'revoked'
                    messages.success(request, f'Staff privileges {status} for {user.get_full_name() or user.username}')
                
                elif action == 'toggle_active':
                    user.is_active = not user.is_active
                    user.save()
                    status = 'activated' if user.is_active else 'deactivated'
                    messages.success(request, f'User {status}: {user.get_full_name() or user.username}')
                
            except User.DoesNotExist:
                messages.error(request, 'User not found')
        
        return redirect('user_management')
    
    context = {
        'page_obj': users_page,
        'teams': teams,
        'search': search_query,
        'team_filter': team_filter,
        'status_filter': status_filter,
        'current_event': current_event,
    }
    
    # If this is an HTMX request, return just the table content
    if request.headers.get('HX-Request'):
        return render(request, 'admin/partials/users_table.html', context)
    
    return render(request, 'admin/user_management.html', context)


@login_required
@staff_required
def user_autocomplete(request):
    """HTMX endpoint for user search autocomplete"""
    from django.db.models import Q
    from django.contrib.auth import get_user_model
    
    query = request.GET.get('q', '').strip()
    if not query or len(query) < 2:
        return render(request, 'admin/partials/user_autocomplete.html', {'users': []})
    
    User = get_user_model()
    users = User.objects.filter(
        Q(username__icontains=query) |
        Q(email__icontains=query) |
        Q(first_name__icontains=query) |
        Q(last_name__icontains=query) |
        Q(playa_name__icontains=query)
    ).select_related('customer')[:10]
    
    return render(request, 'admin/partials/user_autocomplete.html', {'users': users, 'query': query})