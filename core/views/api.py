"""
API views for the volunteer management system
"""
from datetime import datetime, timedelta

from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone

from ..models import *


@login_required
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
    
    # Apply team filter if provided
    if team_id:
        try:
            team_id = int(team_id)
            shifts = shifts.filter(job__team_id=team_id)
        except (ValueError, TypeError):
            pass
    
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
            shifts = shifts.filter(start_time__lte=end_dt)
        except ValueError:
            pass
    
    # Get user's enrollments for this event
    participation = Participation.objects.filter(
        user=request.user,
        event=current_event
    ).first()
    
    if participation:
        enrollments = Enrollment.objects.filter(
            participation=participation,
            shift__in=shifts
        ).select_related('shift')
        enrolled_shifts = {e.shift_id: e for e in enrollments}
    else:
        enrolled_shifts = {}
    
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