from django.db import models
from django.contrib.auth.models import AbstractUser
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.utils import timezone
import json


class Customer(models.Model):
    """Top-level container for all organization data"""
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    
    def __str__(self):
        return self.name


class User(AbstractUser):
    """Extended user model for volunteers and admins"""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, null=True, blank=True)
    playa_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    emergency_contact = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Additional fields can be added via CustomFieldDefinition
    
    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.playa_name})" if self.playa_name else self.get_full_name() or self.username


class Event(models.Model):
    """A specific volunteer initiative with defined timeframe"""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-start_date']
    
    def __str__(self):
        return f"{self.name} ({self.start_date.year})"


class Team(models.Model):
    """Persistent collection of jobs and users across events"""
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    requires_application = models.BooleanField(default=False)  # Can users self-add or need approval?
    events = models.ManyToManyField(Event, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    """Links users to teams with role-based permissions"""
    ROLE_CHOICES = [
        ('member', 'Member'),
        ('lead', 'Team Lead'),
        ('admin', 'Admin'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    joined_at = models.DateTimeField(auto_now_add=True)
    is_approved = models.BooleanField(default=True)  # False if requires_application
    
    class Meta:
        unique_together = ['user', 'team']
    
    def __str__(self):
        return f"{self.user} - {self.team} ({self.role})"


class Job(models.Model):
    """A particular role or function within a Team"""
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    requires_approval = models.BooleanField(default=False)
    min_volunteers = models.IntegerField(default=1)
    max_volunteers = models.IntegerField(null=True, blank=True)  # None = unlimited
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.team.name} - {self.name}"


class Shift(models.Model):
    """A job during a specific time range at an event"""
    job = models.ForeignKey(Job, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    location = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['start_time']
    
    def __str__(self):
        return f"{self.job.name} - {self.start_time.strftime('%Y-%m-%d %H:%M')}"
    
    @property
    def duration_hours(self):
        delta = self.end_time - self.start_time
        return delta.total_seconds() / 3600
    
    @property
    def enrollment_count(self):
        return self.enrollment_set.filter(status='confirmed').count()
    
    @property
    def is_full(self):
        if self.job.max_volunteers:
            return self.enrollment_count >= self.job.max_volunteers
        return False


class Participation(models.Model):
    """Links a User to an Event with event-specific data"""
    STATUS_CHOICES = [
        ('applied', 'Applied'),
        ('accepted', 'Accepted'),
        ('onsite', 'On-site'),
        ('completed', 'Completed'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='applied')
    ticketing_status = models.CharField(max_length=50, blank=True)
    arrival_date = models.DateField(null=True, blank=True)
    departure_date = models.DateField(null=True, blank=True)
    behavioral_standards_signed = models.BooleanField(default=False)
    fee_waiver_sent = models.BooleanField(default=False)
    custom_data = models.JSONField(default=dict, blank=True)  # Flexible schema storage
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['user', 'event']
    
    def __str__(self):
        return f"{self.user} - {self.event}"


class Enrollment(models.Model):
    """A user's signup for a specific shift"""
    STATUS_CHOICES = [
        ('pending', 'Pending Approval'),
        ('confirmed', 'Confirmed'),
        ('checked_in', 'Checked In'),
        ('completed', 'Completed'),
        ('no_show', 'No Show'),
        ('cancelled', 'Cancelled'),
    ]
    
    participation = models.ForeignKey(Participation, on_delete=models.CASCADE)
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed')
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    performance_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['participation', 'shift']
    
    def __str__(self):
        return f"{self.participation.user} - {self.shift}"
    
    def check_in(self):
        self.status = 'checked_in'
        self.checked_in_at = timezone.now()
        self.save()
    
    def check_out(self):
        self.status = 'completed'
        self.checked_out_at = timezone.now()
        self.save()


class IncidentReport(models.Model):
    """Track incidents during events"""
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    filed_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='filed_reports')
    involved_users = models.ManyToManyField(User, blank=True, related_name='incident_reports')
    incident_time = models.DateTimeField()
    description = models.TextField()
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Incident {self.id} - {self.incident_time.strftime('%Y-%m-%d')}"


class CustomFieldDefinition(models.Model):
    """Defines custom fields for extensibility"""
    FIELD_TYPE_CHOICES = [
        ('text', 'Text'),
        ('number', 'Number'),
        ('boolean', 'True/False'),
        ('choice', 'Single Choice'),
        ('date', 'Date'),
    ]
    
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, null=True, blank=True)
    target_model = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    field_name = models.CharField(max_length=100)  # e.g., "t_shirt_size"
    field_label = models.CharField(max_length=200)  # e.g., "T-Shirt Size"
    field_type = models.CharField(max_length=20, choices=FIELD_TYPE_CHOICES)
    choices = models.JSONField(default=list, blank=True)  # For choice fields
    is_required = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['customer', 'event', 'target_model', 'field_name']
    
    def __str__(self):
        return f"{self.field_label} ({self.field_name})"