from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import datetime, timedelta
from core.models import *

User = get_user_model()


class Command(BaseCommand):
    help = 'Creates demo data for the volunteer management system'
    
    def handle(self, *args, **options):
        self.stdout.write('Creating demo data...')
        
        # Create customer
        customer, created = Customer.objects.get_or_create(
            name='Burning Man',
            defaults={'is_active': True}
        )
        self.stdout.write(f'Customer: {customer.name} {"(created)" if created else "(exists)"}')
        
        # Create event
        event_start = timezone.now().date() + timedelta(days=30)
        event_end = event_start + timedelta(days=7)
        
        event, created = Event.objects.get_or_create(
            customer=customer,
            name='Burning Man 2025',
            defaults={
                'description': 'The annual Burning Man event in Black Rock Desert',
                'start_date': event_start,
                'end_date': event_end,
                'is_active': True
            }
        )
        self.stdout.write(f'Event: {event.name} {"(created)" if created else "(exists)"}')
        
        # Create teams
        teams_data = [
            {
                'name': 'Airport Operations',
                'description': 'Manage aircraft arrivals, departures, and ground operations at 88NV',
                'requires_application': False
            },
            {
                'name': 'Airport Greeters',
                'description': 'Welcome pilots and passengers, provide information and assistance',
                'requires_application': False
            },
            {
                'name': 'Flight Line',
                'description': 'Aircraft marshalling, parking, and safety operations',
                'requires_application': True
            },
            {
                'name': 'Unicorn (Fuel)',
                'description': 'Aviation fuel management and distribution',
                'requires_application': True
            },
            {
                'name': 'Scenic Flights',
                'description': 'Coordinate and manage scenic flight operations',
                'requires_application': False
            }
        ]
        
        teams = []
        for team_data in teams_data:
            team, created = Team.objects.get_or_create(
                customer=customer,
                name=team_data['name'],
                defaults={
                    'description': team_data['description'],
                    'requires_application': team_data['requires_application']
                }
            )
            team.events.add(event)
            teams.append(team)
            self.stdout.write(f'Team: {team.name} {"(created)" if created else "(exists)"}')
        
        # Create jobs for each team
        jobs_by_team = {
            'Airport Operations': [
                ('Airport Manager', False, 1, 2),
                ('Operations Coordinator', False, 2, 4),
                ('Radio Operator', False, 2, 6),
                ('Safety Officer', True, 1, 2),
            ],
            'Airport Greeters': [
                ('Lead Greeter', False, 1, 2),
                ('Greeter', False, 4, 10),
                ('Information Desk', False, 2, 4),
            ],
            'Flight Line': [
                ('Ramp Boss', True, 1, 1),
                ('Aircraft Marshal', True, 2, 6),
                ('Safety Spotter', True, 2, 4),
            ],
            'Unicorn (Fuel)': [
                ('Fuel Manager', True, 1, 1),
                ('Fuel Technician', True, 2, 4),
                ('Fuel Support', False, 2, 4),
            ],
            'Scenic Flights': [
                ('Flight Coordinator', False, 1, 2),
                ('Passenger Check-in', False, 2, 4),
                ('Flight Manifest', False, 1, 2),
            ]
        }
        
        for team in teams:
            if team.name in jobs_by_team:
                for job_name, requires_approval, min_vol, max_vol in jobs_by_team[team.name]:
                    job, created = Job.objects.get_or_create(
                        team=team,
                        name=job_name,
                        defaults={
                            'description': f'{job_name} position for {team.name}',
                            'requires_approval': requires_approval,
                            'min_volunteers': min_vol,
                            'max_volunteers': max_vol
                        }
                    )
                    if created:
                        self.stdout.write(f'  Job: {job.name} (created)')
        
        # Create shifts for the event
        shift_times = [
            ('06:00', '10:00'),
            ('10:00', '14:00'),
            ('14:00', '18:00'),
            ('18:00', '22:00'),
        ]
        
        shifts_created = 0
        for team in teams[:3]:  # Create shifts for first 3 teams
            jobs = Job.objects.filter(team=team)
            for job in jobs[:2]:  # First 2 jobs per team
                for day_offset in range(7):  # Create shifts for each day of event
                    shift_date = event_start + timedelta(days=day_offset)
                    for start_str, end_str in shift_times[:2]:  # Morning and afternoon shifts
                        start_time = timezone.make_aware(
                            datetime.combine(shift_date, datetime.strptime(start_str, '%H:%M').time())
                        )
                        end_time = timezone.make_aware(
                            datetime.combine(shift_date, datetime.strptime(end_str, '%H:%M').time())
                        )
                        
                        shift, created = Shift.objects.get_or_create(
                            job=job,
                            event=event,
                            start_time=start_time,
                            end_time=end_time,
                            defaults={
                                'location': '88NV Airport',
                                'notes': f'{job.name} shift on {shift_date.strftime("%A")}'
                            }
                        )
                        if created:
                            shifts_created += 1
        
        self.stdout.write(f'Created {shifts_created} shifts')
        
        # Create a demo user if it doesn't exist
        demo_user, created = User.objects.get_or_create(
            username='demo_volunteer',
            defaults={
                'email': 'volunteer@example.com',
                'first_name': 'Demo',
                'last_name': 'Volunteer',
                'playa_name': 'Dusty Wings',
                'customer': customer,
                'is_staff': False,
                'is_superuser': False
            }
        )
        if created:
            demo_user.set_password('demo123')
            demo_user.save()
            self.stdout.write('Created demo user: demo_volunteer / demo123')
        
        # Create an admin user if it doesn't exist
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@example.com',
                'first_name': 'Admin',
                'last_name': 'User',
                'customer': customer,
                'is_staff': True,
                'is_superuser': True
            }
        )
        if created:
            admin_user.set_password('admin123')
            admin_user.save()
            self.stdout.write('Created admin user: admin / admin123')
        
        # Add demo user to a team
        membership, created = TeamMembership.objects.get_or_create(
            user=demo_user,
            team=teams[0],  # Airport Operations
            defaults={
                'role': 'member',
                'is_approved': True
            }
        )
        if created:
            self.stdout.write(f'Added {demo_user.username} to {teams[0].name}')
        
        # Create a participation record
        participation, created = Participation.objects.get_or_create(
            user=demo_user,
            event=event,
            defaults={
                'status': 'accepted',
                'arrival_date': event_start,
                'departure_date': event_end,
                'behavioral_standards_signed': True
            }
        )
        
        # Sign up demo user for a shift
        first_shift = Shift.objects.filter(event=event, job__team=teams[0]).first()
        if first_shift:
            enrollment, created = Enrollment.objects.get_or_create(
                participation=participation,
                shift=first_shift,
                defaults={'status': 'confirmed'}
            )
            if created:
                self.stdout.write(f'Enrolled {demo_user.username} in a shift')
        
        self.stdout.write(self.style.SUCCESS('Demo data setup complete!'))