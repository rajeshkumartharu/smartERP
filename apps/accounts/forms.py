from django import forms
from django.contrib.auth.password_validation import validate_password
from apps.accounts.models import User


class UserRegistrationForm(forms.ModelForm):
    """
    Form for registering a new User (admin-side).
    Password is auto-generated; email is sent to the user.
    """

    # Expose role so we can validate it in the view
    role = forms.ChoiceField(
        choices=User.role_choices,
        widget=forms.Select(attrs={
            'class': 'form-select',
            'id': 'roleSelect',
        })
    )

    class Meta:
        model = User
        fields = [
            'username',
            'email',
            'first_name',
            'last_name',
            'role',
        ]
        widgets = {
            'username': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter Username',
                'autofocus': True,
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter Email Address',
            }),
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter First Name',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter Last Name',
            }),
        }

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name', '').strip()
        if not first_name:
            raise forms.ValidationError("First name is required.")
        return first_name

    def clean_last_name(self):
        last_name = self.cleaned_data.get('last_name', '').strip()
        if not last_name:
            raise forms.ValidationError("Last name is required.")
        return last_name


class ChangePasswordForm(forms.Form):
    """
    Form for the forced first-login password change.
    """
    current_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Current Password',
            'id': 'currentPassword',
        }),
        label='Current Password',
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'New Password',
            'id': 'newPassword',
        }),
        label='New Password',
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm New Password',
            'id': 'confirmPassword',
        }),
        label='Confirm New Password',
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        current_password = self.cleaned_data.get('current_password')
        if self.user and current_password:
            if not self.user.check_password(current_password):
                raise forms.ValidationError("Current password is incorrect.")
        return current_password

    def clean(self):
        cleaned = super().clean()
        new_password = cleaned.get('new_password')
        confirm_password = cleaned.get('confirm_password')
        if new_password and confirm_password:
            if new_password != confirm_password:
                raise forms.ValidationError("New passwords do not match.")
            if self.user:
                try:
                    validate_password(new_password, user=self.user)
                except forms.ValidationError as e:
                    self.add_error('new_password', e)
        return cleaned


class PasswordChangeRequestForm(forms.Form):

    reason = forms.CharField(
        required=False,
        label="Reason",
        widget=forms.Textarea(
            attrs={
                "class": (
                    "w-full px-4 py-3 border border-gray-300 "
                    "rounded-xl text-sm resize-none "
                    "focus:outline-none focus:ring-2 "
                    "focus:ring-blue-400"
                ),
                "rows": 4,
                "placeholder": (
                    "Example: I forgot my password and cannot log in."
                ),
            }
        ),
    )
