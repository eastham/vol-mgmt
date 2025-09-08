from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import *


class UserAdmin(BaseUserAdmin):
    """Extended User admin with custom fields"""
    list_display = ['username', 'email', 'first_name', 'last_name', 'playa_name', 'is_staff']
    list_filter = ['is_staff', 'is_superuser', 'is_active', 'customer']
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Additional Info', {'fields': ('customer', 'playa_name', 'phone', 'emergency_contact')}),
    )
    search_fields = ['username', 'email', 'first_name', 'last_name', 'playa_name']


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name']


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ['name', 'customer', 'start_date', 'end_date', 'is_active']
    list_filter = ['is_active', 'customer', 'start_date']
    search_fields = ['name', 'description']
    date_hierarchy = 'start_date'


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ['name', 'customer', 'requires_application', 'created_at']
    list_filter = ['requires_application', 'customer', 'created_at']
    search_fields = ['name', 'description']
    filter_horizontal = ['events']


class TeamMembershipInline(admin.TabularInline):
    model = TeamMembership
    extra = 1


@admin.register(TeamMembership)
class TeamMembershipAdmin(admin.ModelAdmin):
    list_display = ['user', 'team', 'role', 'is_approved', 'joined_at']
    list_filter = ['role', 'is_approved', 'team']
    search_fields = ['user__username', 'user__email', 'team__name']
    list_editable = ['is_approved', 'role']


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ['name', 'team', 'requires_approval', 'min_volunteers', 'max_volunteers']
    list_filter = ['requires_approval', 'team']
    search_fields = ['name', 'description', 'team__name']


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ['job', 'event', 'start_time', 'end_time', 'location', 'enrollment_count']
    list_filter = ['event', 'job__team', 'start_time']
    search_fields = ['job__name', 'location', 'notes']
    date_hierarchy = 'start_time'
    
    def enrollment_count(self, obj):
        return obj.enrollment_count
    enrollment_count.short_description = 'Enrollments'


@admin.register(Participation)
class ParticipationAdmin(admin.ModelAdmin):
    list_display = ['user', 'event', 'status', 'arrival_date', 'departure_date', 'behavioral_standards_signed']
    list_filter = ['status', 'event', 'behavioral_standards_signed']
    search_fields = ['user__username', 'user__email', 'event__name']
    list_editable = ['status', 'behavioral_standards_signed']


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['participation', 'shift', 'status', 'checked_in_at', 'checked_out_at']
    list_filter = ['status', 'shift__event', 'shift__job__team']
    search_fields = ['participation__user__username', 'participation__user__email', 'shift__job__name']
    list_editable = ['status']
    
    actions = ['mark_checked_in', 'mark_completed']
    
    def mark_checked_in(self, request, queryset):
        for enrollment in queryset:
            enrollment.check_in()
        self.message_user(request, f"{queryset.count()} enrollments marked as checked in.")
    mark_checked_in.short_description = "Mark selected as checked in"
    
    def mark_completed(self, request, queryset):
        for enrollment in queryset:
            enrollment.check_out()
        self.message_user(request, f"{queryset.count()} enrollments marked as completed.")
    mark_completed.short_description = "Mark selected as completed"


@admin.register(IncidentReport)
class IncidentReportAdmin(admin.ModelAdmin):
    list_display = ['id', 'event', 'filed_by', 'incident_time', 'created_at']
    list_filter = ['event', 'incident_time']
    search_fields = ['description', 'resolution']
    filter_horizontal = ['involved_users']


@admin.register(CustomFieldDefinition)
class CustomFieldDefinitionAdmin(admin.ModelAdmin):
    list_display = ['field_label', 'field_name', 'field_type', 'customer', 'event', 'is_required']
    list_filter = ['field_type', 'is_required', 'customer', 'event']
    search_fields = ['field_name', 'field_label']


# Register the custom User model
admin.site.register(User, UserAdmin)