from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User, Participation, CustomFieldDefinition
import json


class SignUpForm(UserCreationForm):
    """User registration form with extended fields"""
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        })
    )
    first_name = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        })
    )
    last_name = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        })
    )
    playa_name = forms.CharField(
        max_length=100,
        required=False,
        help_text='Your Burning Man playa name (optional)',
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'placeholder': 'Optional'
        })
    )
    phone = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'placeholder': '(555) 123-4567'
        })
    )
    
    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'playa_name', 'phone', 'password1', 'password2')
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs['class'] = 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        self.fields['password2'].widget.attrs['class'] = 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'


class ParticipationForm(forms.ModelForm):
    """Form for event participation with custom fields"""
    arrival_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        })
    )
    departure_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
        })
    )
    
    class Meta:
        model = Participation
        fields = ['arrival_date', 'departure_date', 'behavioral_standards_signed']
        widgets = {
            'behavioral_standards_signed': forms.CheckboxInput(attrs={
                'class': 'mr-2'
            })
        }
    
    def __init__(self, *args, **kwargs):
        event = kwargs.pop('event', None)
        super().__init__(*args, **kwargs)
        
        # Add custom fields if defined
        if event and self.instance:
            custom_fields = CustomFieldDefinition.objects.filter(
                event=event,
                target_model__model='participation'
            )
            
            for field_def in custom_fields:
                field_name = f'custom_{field_def.field_name}'
                initial_value = self.instance.custom_data.get(field_def.field_name, '')
                
                if field_def.field_type == 'text':
                    self.fields[field_name] = forms.CharField(
                        label=field_def.field_label,
                        required=field_def.is_required,
                        initial=initial_value,
                        widget=forms.TextInput(attrs={
                            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
                        })
                    )
                elif field_def.field_type == 'number':
                    self.fields[field_name] = forms.IntegerField(
                        label=field_def.field_label,
                        required=field_def.is_required,
                        initial=initial_value or 0,
                        widget=forms.NumberInput(attrs={
                            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
                        })
                    )
                elif field_def.field_type == 'boolean':
                    self.fields[field_name] = forms.BooleanField(
                        label=field_def.field_label,
                        required=False,
                        initial=initial_value == True,
                        widget=forms.CheckboxInput(attrs={
                            'class': 'mr-2'
                        })
                    )
                elif field_def.field_type == 'choice':
                    choices = [(c, c) for c in field_def.choices]
                    self.fields[field_name] = forms.ChoiceField(
                        label=field_def.field_label,
                        choices=choices,
                        required=field_def.is_required,
                        initial=initial_value,
                        widget=forms.Select(attrs={
                            'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
                        })
                    )
    
    def save(self, commit=True):
        instance = super().save(commit=False)
        
        # Save custom fields to JSON
        custom_data = instance.custom_data or {}
        for field_name, value in self.cleaned_data.items():
            if field_name.startswith('custom_'):
                actual_field_name = field_name.replace('custom_', '')
                custom_data[actual_field_name] = value
        
        instance.custom_data = custom_data
        
        if commit:
            instance.save()
        
        return instance


class UserProfileForm(forms.ModelForm):
    """Form for updating user profile information"""
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'playa_name', 'phone']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500'
            }),
            'playa_name': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': 'Optional'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'w-full px-4 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
                'placeholder': '(555) 123-4567'
            }),
        }