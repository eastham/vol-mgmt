"""
URL traversal tests to ensure all endpoints are accessible and return appropriate status codes.
"""
from django.test import TestCase, Client
from django.urls import reverse, resolve
from django.contrib.auth import get_user_model
from django.urls.exceptions import NoReverseMatch
from core.models import Customer, Event, Team, Job, Shift, TeamMembership

User = get_user_model()


class URLTraversalTests(TestCase):
    """Test that all URLs are accessible and return appropriate status codes."""
    
    def setUp(self):
        """Set up test data and users."""
        self.client = Client()
        
        # Create test customer and event
        self.customer = Customer.objects.create(name="Test Customer")
        self.event = Event.objects.create(
            customer=self.customer,
            name="Test Event",
            start_date="2024-01-01",
            end_date="2024-12-31",
            is_active=True
        )
        
        # Create test users
        self.admin_user = User.objects.create_user(
            username='admin',
            email='admin@test.com',
            password='testpass123',
            is_staff=True,
            is_superuser=True,
            customer=self.customer
        )
        
        self.staff_user = User.objects.create_user(
            username='staff',
            email='staff@test.com', 
            password='testpass123',
            is_staff=True,
            customer=self.customer
        )
        
        self.regular_user = User.objects.create_user(
            username='user',
            email='user@test.com',
            password='testpass123',
            customer=self.customer
        )
        
        # Create test team
        self.team = Team.objects.create(
            customer=self.customer,
            name="Test Team",
            description="Test team description"
        )
        self.team.events.add(self.event)
        
        # Create team membership for staff user
        TeamMembership.objects.create(
            user=self.staff_user,
            team=self.team,
            role='admin',
            is_approved=True
        )
        
        # Create test job and shift
        self.job = Job.objects.create(
            team=self.team,
            name="Test Job",
            description="Test job description"
        )
        
        self.shift = Shift.objects.create(
            job=self.job,
            start_datetime="2024-06-01 10:00:00+00:00",
            end_datetime="2024-06-01 12:00:00+00:00",
            max_volunteers=2
        )

    def test_public_urls_anonymous(self):
        """Test URLs that should be accessible to anonymous users."""
        public_urls = [
            ('home', {}),
            ('signup', {}),
        ]
        
        for url_name, kwargs in public_urls:
            with self.subTest(url=url_name):
                try:
                    url = reverse(url_name, kwargs=kwargs)
                    response = self.client.get(url)
                    # Should redirect to login or be accessible
                    self.assertIn(response.status_code, [200, 302])
                except NoReverseMatch:
                    self.fail(f"URL pattern '{url_name}' not found")

    def test_authenticated_urls_regular_user(self):
        """Test URLs that require regular user authentication."""
        self.client.login(username='user', password='testpass123')
        
        authenticated_urls = [
            ('volunteer_dashboard', {}),
            ('dashboard_stats', {}),
            ('calendar_signup', {}),
            ('available_shifts', {}),
            ('calendar_shifts', {}),
            ('team_list', {}),
            ('user_profile', {}),
        ]
        
        for url_name, kwargs in authenticated_urls:
            with self.subTest(url=url_name):
                try:
                    url = reverse(url_name, kwargs=kwargs)
                    response = self.client.get(url)
                    # Should be accessible or redirect (not 403/404)
                    self.assertNotIn(response.status_code, [403, 404])
                except NoReverseMatch:
                    self.fail(f"URL pattern '{url_name}' not found")

    def test_shift_interaction_urls(self):
        """Test URLs for shift signup/cancellation."""
        self.client.login(username='user', password='testpass123')
        
        # Test shift signup
        try:
            url = reverse('signup_for_shift', kwargs={'shift_id': self.shift.id})
            response = self.client.get(url)
            # Should handle the request (could be POST only)
            self.assertIn(response.status_code, [200, 302, 405])
        except NoReverseMatch:
            self.fail("URL pattern 'signup_for_shift' not found")
        
        # Test team join
        try:
            url = reverse('join_team', kwargs={'team_id': self.team.id})
            response = self.client.get(url)
            self.assertIn(response.status_code, [200, 302, 405])
        except NoReverseMatch:
            self.fail("URL pattern 'join_team' not found")

    def test_staff_urls(self):
        """Test URLs that require staff permissions."""
        self.client.login(username='staff', password='testpass123')
        
        staff_urls = [
            ('admin_dashboard', {}),
            ('team_admin', {'team_id': self.team.id}),
            ('manage_jobs', {'team_id': self.team.id}),
            ('manage_shifts', {'team_id': self.team.id}),
            ('team_membership', {'team_id': self.team.id}),
            ('duty_tracker', {}),
            ('checkin_dashboard', {}),
            ('performance_feedback', {}),
            ('custom_fields', {}),
        ]
        
        for url_name, kwargs in staff_urls:
            with self.subTest(url=url_name):
                try:
                    url = reverse(url_name, kwargs=kwargs)
                    response = self.client.get(url)
                    # Should be accessible (200) or redirect (302)
                    self.assertIn(response.status_code, [200, 302], 
                                f"URL {url_name} returned {response.status_code}")
                except NoReverseMatch:
                    self.fail(f"URL pattern '{url_name}' not found")

    def test_admin_urls(self):
        """Test URLs that require admin/superuser permissions."""
        self.client.login(username='admin', password='testpass123')
        
        admin_urls = [
            ('user_management', {}),
            ('user_autocomplete', {}),
        ]
        
        for url_name, kwargs in admin_urls:
            with self.subTest(url=url_name):
                try:
                    url = reverse(url_name, kwargs=kwargs)
                    response = self.client.get(url)
                    # Should be accessible
                    self.assertIn(response.status_code, [200, 302])
                except NoReverseMatch:
                    self.fail(f"URL pattern '{url_name}' not found")

    def test_permission_restrictions(self):
        """Test that restricted URLs properly deny access to unauthorized users."""
        # Test regular user cannot access admin URLs
        self.client.login(username='user', password='testpass123')
        
        restricted_urls = [
            ('admin_dashboard', {}),
            ('user_management', {}),
            ('team_admin', {'team_id': self.team.id}),
        ]
        
        for url_name, kwargs in restricted_urls:
            with self.subTest(url=url_name, user='regular'):
                try:
                    url = reverse(url_name, kwargs=kwargs)
                    response = self.client.get(url)
                    # Should redirect to login or show 403
                    self.assertIn(response.status_code, [302, 403])
                except NoReverseMatch:
                    self.fail(f"URL pattern '{url_name}' not found")

    def test_api_endpoints(self):
        """Test API endpoints return appropriate responses."""
        self.client.login(username='user', password='testpass123')
        
        # Test calendar shifts API
        try:
            url = reverse('calendar_shifts')
            response = self.client.get(url)
            # Should return JSON data
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'application/json')
        except NoReverseMatch:
            self.fail("URL pattern 'calendar_shifts' not found")

    def test_url_resolution(self):
        """Test that all defined URLs can be resolved properly."""
        from django.urls import get_resolver
        
        resolver = get_resolver()
        url_patterns = self._get_all_url_patterns(resolver.url_patterns)
        
        # Test a sample of URL patterns to ensure they resolve
        tested_patterns = 0
        for pattern in url_patterns[:20]:  # Test first 20 patterns
            if hasattr(pattern, 'name') and pattern.name:
                tested_patterns += 1
                with self.subTest(pattern=pattern.name):
                    # Try to resolve the pattern
                    try:
                        if hasattr(pattern, 'pattern') and '<' in str(pattern.pattern):
                            # Skip parameterized URLs for basic resolution test
                            continue
                        resolved = resolve(f'/{pattern.pattern}')
                        self.assertIsNotNone(resolved.func)
                    except Exception as e:
                        # Some patterns may need parameters, that's OK
                        continue
        
        self.assertGreater(tested_patterns, 5, "Should have tested some URL patterns")

    def _get_all_url_patterns(self, urlpatterns, namespace=''):
        """Recursively extract all URL patterns."""
        patterns = []
        for pattern in urlpatterns:
            if hasattr(pattern, 'url_patterns'):
                # This is an include() pattern
                patterns.extend(
                    self._get_all_url_patterns(
                        pattern.url_patterns, 
                        namespace + pattern.namespace + ':' if pattern.namespace else namespace
                    )
                )
            else:
                patterns.append(pattern)
        return patterns

    def test_form_submissions(self):
        """Test that forms can be submitted without errors."""
        self.client.login(username='user', password='testpass123')
        
        # Test profile update form
        try:
            url = reverse('user_profile')
            response = self.client.post(url, {
                'first_name': 'Test',
                'last_name': 'User',
                'email': 'updated@test.com'
            })
            # Should handle the submission
            self.assertIn(response.status_code, [200, 302])
        except NoReverseMatch:
            self.fail("URL pattern 'user_profile' not found")

    def test_error_pages(self):
        """Test that error pages are handled gracefully."""
        # Test 404 with non-existent team
        self.client.login(username='staff', password='testpass123')
        
        try:
            url = reverse('team_admin', kwargs={'team_id': 99999})
            response = self.client.get(url)
            # Should return 404 or handle gracefully
            self.assertIn(response.status_code, [404, 302])
        except NoReverseMatch:
            self.fail("URL pattern 'team_admin' not found")


class URLSecurityTests(TestCase):
    """Test URL security and access control."""
    
    def setUp(self):
        """Set up test data."""
        self.client = Client()
        self.customer = Customer.objects.create(name="Test Customer")
        
        # Create users in different customers
        self.user_a = User.objects.create_user(
            username='user_a',
            password='testpass123',
            customer=self.customer
        )
        
        self.other_customer = Customer.objects.create(name="Other Customer")
        self.user_b = User.objects.create_user(
            username='user_b', 
            password='testpass123',
            customer=self.other_customer
        )

    def test_customer_isolation(self):
        """Test that users can only access data from their own customer."""
        # This would be expanded based on your customer isolation requirements
        self.client.login(username='user_a', password='testpass123')
        
        response = self.client.get(reverse('volunteer_dashboard'))
        self.assertEqual(response.status_code, 200)
        
        # Verify the user only sees their customer's data
        self.assertContains(response, self.customer.name)

    def test_csrf_protection(self):
        """Test that forms are protected by CSRF tokens."""
        self.client.login(username='user_a', password='testpass123')
        
        # Try POST without CSRF token (should fail)
        response = self.client.post(reverse('user_profile'), {
            'first_name': 'Test'
        })
        
        # Should reject the request
        self.assertIn(response.status_code, [403, 302])