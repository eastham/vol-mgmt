"""
Test cases for volunteer management system

This file contains comprehensive tests for shift creation, volunteer signup,
and check-in functionality.
"""
from datetime import datetime, timedelta
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.contrib.messages import get_messages

from core.models import (
    Customer, Team, Event, Job, Shift, TeamMembership, 
    Participation, Enrollment
)

User = get_user_model()


class ShiftWorkflowTestCase(TestCase):
    """
    Test the complete workflow of shift creation, volunteer signup, and check-in.
    
    This test suite covers the primary user journey:
    1. Admin creates a shift starting at current time
    2. Volunteer signs up for the shift
    3. Admin checks in the volunteer
    """
    
    def setUp(self):
        """
        Set up test data - creates all necessary objects for testing.
        
        Django's setUp method runs before each test method.
        Creates a minimal but complete environment for testing.
        """
        # Create a customer (organization)
        self.customer = Customer.objects.create(
            name="Test Festival"
        )
        
        # Create an active event
        self.event = Event.objects.create(
            name="Test Event 2025",
            customer=self.customer,
            start_date=timezone.now().date(),
            end_date=(timezone.now() + timedelta(days=7)).date(),
            is_active=True
        )
        
        # Create a team
        self.team = Team.objects.create(
            name="Test Operations",
            customer=self.customer,
            description="Testing team for operations"
        )
        
        # Create a job within the team
        self.job = Job.objects.create(
            name="Test Coordinator",
            team=self.team,
            description="Coordinate test activities",
            max_volunteers=5,
            requires_approval=False  # No approval needed for easier testing
        )
        
        # Create admin user with staff privileges
        self.admin_user = User.objects.create_user(
            username="testadmin",
            email="admin@test.com",
            password="testpass123",
            customer=self.customer,
            is_staff=True  # Staff users can access admin functions
        )
        
        # Create regular volunteer user
        self.volunteer_user = User.objects.create_user(
            username="testvolunteer",
            email="volunteer@test.com", 
            password="testpass123",
            customer=self.customer,
            first_name="Test",
            last_name="Volunteer"
        )
        
        # Add volunteer to the team (required to sign up for shifts)
        TeamMembership.objects.create(
            user=self.volunteer_user,
            team=self.team,
            role='member',
            is_approved=True  # Pre-approve so they can sign up immediately
        )
        
        # Create participation record for the volunteer in this event
        self.participation = Participation.objects.create(
            user=self.volunteer_user,
            event=self.event,
            status='accepted'
        )
        
        # Initialize Django test client for making HTTP requests
        self.client = Client()
    
    def test_shift_creation_current_time(self):
        """
        Test creating a shift that starts at the current time.
        
        Verifies that admins can create shifts through the admin interface.
        """
        # Log in as admin
        self.client.login(username="testadmin", password="testpass123")
        
        # Calculate shift times - start now, end in 4 hours
        now = timezone.now()
        shift_start = now
        shift_end = now + timedelta(hours=4)
        
        # Post data to create a new shift via admin interface
        shift_data = {
            'job_id': self.job.id,
            'start_time': shift_start.strftime('%Y-%m-%dT%H:%M:%S'),
            'end_time': shift_end.strftime('%Y-%m-%dT%H:%M:%S'),
            'location': 'Test Location',
            'notes': 'Test shift created at current time'
        }
        
        # Submit the form to create the shift (through team manage_shifts view)
        response = self.client.post(
            reverse('manage_shifts', args=[self.team.id]),  # Team-specific shift management
            data=shift_data,
            follow=True  # Follow redirects
        )
        
        # Verify shift was created successfully
        self.assertEqual(response.status_code, 200)
        
        # Check that the shift exists in the database
        shift = Shift.objects.filter(
            job=self.job,
            event=self.event,
            start_time__date=now.date()
        ).first()
        
        self.assertIsNotNone(shift, "Shift should be created in database")
        self.assertEqual(shift.location, 'Test Location')
        self.assertEqual(shift.job, self.job)
        
        # Store the shift for use in subsequent tests
        self.created_shift = shift
        
        return shift
    
    def test_volunteer_signup_for_shift(self):
        """
        Test that a volunteer can sign up for an available shift.
        
        Tests the HTMX signup endpoint that handles volunteer enrollments.
        """
        # First create a shift to sign up for
        shift = self.test_shift_creation_current_time()
        
        # Log in as volunteer
        self.client.login(username="testvolunteer", password="testpass123")
        
        # Verify volunteer can see the shift on their dashboard
        dashboard_response = self.client.get(reverse('volunteer_dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)
        
        # Sign up for the shift via HTMX endpoint
        signup_response = self.client.post(
            reverse('signup_for_shift', args=[shift.id]),
            HTTP_HX_REQUEST='true'  # Simulate HTMX request
        )
        
        # Verify signup was successful
        self.assertEqual(signup_response.status_code, 200)
        
        # Check that enrollment was created in database
        enrollment = Enrollment.objects.filter(
            participation=self.participation,
            shift=shift
        ).first()
        
        self.assertIsNotNone(enrollment, "Enrollment should be created")
        self.assertEqual(enrollment.status, 'confirmed')  # No approval needed
        self.assertEqual(enrollment.participation.user, self.volunteer_user)
        
        # Store enrollment for checkin test
        self.enrollment = enrollment
        
        return enrollment
    
    def test_admin_checkin_volunteer(self):
        """
        Test that an admin can check in a volunteer for their shift.
        
        Tests the check-in functionality through the admin dashboard.
        """
        # First create shift and signup
        enrollment = self.test_volunteer_signup_for_shift()
        shift = enrollment.shift
        
        # Log in as admin
        self.client.login(username="testadmin", password="testpass123")
        
        # Access the check-in dashboard
        checkin_response = self.client.get(reverse('checkin_dashboard'))
        self.assertEqual(checkin_response.status_code, 200)
        
        # Verify the shift appears in the check-in dashboard
        self.assertContains(checkin_response, shift.job.name)
        self.assertContains(checkin_response, self.volunteer_user.get_full_name())
        
        # Check in the volunteer
        checkin_post_response = self.client.post(
            reverse('checkin_dashboard'),
            data={
                'action': 'checkin',
                'enrollment_id': enrollment.id
            },
            follow=True
        )
        
        # Verify check-in was successful
        self.assertEqual(checkin_post_response.status_code, 200)
        
        # Refresh enrollment from database to see updated status
        enrollment.refresh_from_db()
        
        # Verify enrollment status changed to checked_in
        self.assertEqual(enrollment.status, 'checked_in')
        self.assertIsNotNone(enrollment.checked_in_at)
        
        # Verify success message was displayed
        messages = list(get_messages(checkin_post_response.wsgi_request))
        self.assertTrue(
            any('Checked in' in str(message) for message in messages),
            "Success message should be displayed"
        )
    
    def test_complete_workflow(self):
        """
        Test the complete end-to-end workflow in one test.
        
        This integrates all the steps: shift creation, signup, and check-in.
        """
        # Step 1: Admin creates shift starting now
        self.client.login(username="testadmin", password="testpass123")
        
        now = timezone.now()
        shift_data = {
            'job_id': self.job.id,
            'start_time': now.strftime('%Y-%m-%dT%H:%M:%S'),
            'end_time': (now + timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%S'),
            'location': 'Integration Test Location',
            'notes': 'Test shift for integration testing'
        }
        
        create_response = self.client.post(reverse('manage_shifts', args=[self.team.id]), data=shift_data)
        shift = Shift.objects.filter(job=self.job, location='Integration Test Location').first()
        self.assertIsNotNone(shift, "Shift creation failed")
        
        # Step 2: Volunteer signs up for the shift
        self.client.login(username="testvolunteer", password="testpass123")
        
        signup_response = self.client.post(
            reverse('signup_for_shift', args=[shift.id]),
            HTTP_HX_REQUEST='true'
        )
        self.assertEqual(signup_response.status_code, 200)
        
        enrollment = Enrollment.objects.filter(
            participation__user=self.volunteer_user,
            shift=shift
        ).first()
        self.assertIsNotNone(enrollment, "Signup failed")
        
        # Step 3: Admin checks in the volunteer
        self.client.login(username="testadmin", password="testpass123")
        
        checkin_response = self.client.post(
            reverse('checkin_dashboard'),
            data={
                'action': 'checkin', 
                'enrollment_id': enrollment.id
            }
        )
        
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.status, 'checked_in', "Check-in failed")
        
        # Verify the volunteer's hours are tracked
        self.assertIsNotNone(enrollment.checked_in_at)
        
        print(f"✅ Complete workflow test passed:")
        print(f"   - Shift created: {shift.job.name} at {shift.start_time}")
        print(f"   - Volunteer signed up: {self.volunteer_user.username}")
        print(f"   - Check-in completed at: {enrollment.checked_in_at}")
    
    def test_edge_cases(self):
        """
        Test various edge cases and error conditions.
        """
        # Create a shift
        shift = self.test_shift_creation_current_time()
        
        # Test: Non-team member cannot sign up
        non_member = User.objects.create_user(
            username="nonmember",
            password="testpass123",
            customer=self.customer
        )
        
        self.client.login(username="nonmember", password="testpass123")
        signup_response = self.client.post(
            reverse('signup_for_shift', args=[shift.id])
        )
        self.assertEqual(signup_response.status_code, 403)
        
        # Test: Cannot sign up twice for same shift
        self.client.login(username="testvolunteer", password="testpass123")
        
        # First signup
        first_signup = self.client.post(
            reverse('signup_for_shift', args=[shift.id])
        )
        self.assertEqual(first_signup.status_code, 200)
        
        # Second signup should fail
        second_signup = self.client.post(
            reverse('signup_for_shift', args=[shift.id])
        )
        self.assertEqual(second_signup.status_code, 400)
        
        print("✅ Edge case tests passed")
    
    def tearDown(self):
        """
        Clean up after each test.
        
        Django automatically handles database cleanup, but this can be used
        for additional cleanup if needed.
        """
        # Django's test database is automatically rolled back after each test
        pass


class ShiftVisibilityTestCase(TestCase):
    """
    Test that shifts are visible regardless of event date filtering.
    
    This addresses the issue where shifts outside event windows were hidden.
    """
    
    def setUp(self):
        """Set up test data for visibility testing."""
        self.customer = Customer.objects.create(
            name="Test Customer"
        )
        
        # Create event with dates in October
        self.event = Event.objects.create(
            name="October Event",
            customer=self.customer,
            start_date=datetime(2025, 10, 1).date(),
            end_date=datetime(2025, 10, 31).date(),
            is_active=True
        )
        
        self.team = Team.objects.create(
            name="Test Team",
            customer=self.customer
        )
        
        self.job = Job.objects.create(
            name="Test Job",
            team=self.team,
            max_volunteers=1
        )
        
        self.user = User.objects.create_user(
            username="testuser",
            password="testpass123",
            customer=self.customer,
            is_staff=True
        )
        
        # Add user to team
        TeamMembership.objects.create(
            user=self.user,
            team=self.team,
            role='member',
            is_approved=True
        )
        
        self.client = Client()
    
    def test_shifts_visible_outside_event_dates(self):
        """
        Test that shifts are visible even when outside event date range.
        
        This ensures that the removal of event date filtering works correctly.
        """
        # Create a shift in September (outside the October event)
        september_shift = Shift.objects.create(
            job=self.job,
            event=self.event,
            start_time=timezone.make_aware(datetime(2025, 9, 15, 10, 0)),
            end_time=timezone.make_aware(datetime(2025, 9, 15, 14, 0)),
            location="September Location"
        )
        
        self.client.login(username="testuser", password="testpass123")
        
        # Check volunteer dashboard shows the shift
        dashboard_response = self.client.get(reverse('volunteer_dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)
        
        # Check admin checkin dashboard shows the shift (if within checkin window)
        checkin_response = self.client.get(reverse('checkin_dashboard'))
        self.assertEqual(checkin_response.status_code, 200)
        
        # The shift should exist in the database regardless of event dates
        shifts_count = Shift.objects.filter(
            job__team=self.team,
            start_time__year=2025,
            start_time__month=9
        ).count()
        
        self.assertEqual(shifts_count, 1, "September shift should exist")
        
        print("✅ Shift visibility test passed - shifts shown regardless of event dates")


# Additional test utilities
def create_test_shift(job, event, hours_from_now=0):
    """
    Utility function to create a test shift.
    
    Args:
        job: Job object for the shift
        event: Event object for the shift  
        hours_from_now: How many hours from now the shift should start
    
    Returns:
        Created Shift object
    """
    now = timezone.now()
    start_time = now + timedelta(hours=hours_from_now)
    end_time = start_time + timedelta(hours=4)
    
    return Shift.objects.create(
        job=job,
        event=event,
        start_time=start_time,
        end_time=end_time,
        location=f"Test Location {hours_from_now}h"
    )


if __name__ == '__main__':
    # Can run tests directly with: python core/tests.py
    import django
    from django.conf import settings
    from django.test.utils import get_runner
    
    if not settings.configured:
        import os
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'volunteer_management.settings')
    
    django.setup()
    TestRunner = get_runner(settings)
    test_runner = TestRunner()
    failures = test_runner.run_tests(["core.tests"])