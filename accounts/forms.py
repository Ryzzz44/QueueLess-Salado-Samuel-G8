from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User, phone_validator

MAX_PHOTO_SIZE = 2 * 1024 * 1024  # 2 MB
ALLOWED_PHOTO_TYPES = ('jpg', 'jpeg', 'png', 'webp')


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    contact_number = forms.CharField(
        max_length=20, required=False, validators=[phone_validator],
        help_text='Optional. Format: 09171234567',
    )

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'contact_number')

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()

    def clean_last_name(self):
        return self.cleaned_data['last_name'].strip()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT  # public sign-ups are always Students
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    error_messages = {
        'invalid_login': 'Invalid username or password. Please try again.',
        'inactive': 'This account is inactive.',
    }


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'contact_number', 'profile_photo')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        self.fields['contact_number'].help_text = 'Optional. Format: 09171234567'
        self.fields['profile_photo'].help_text = 'JPG, PNG or WEBP, up to 2 MB.'

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()

    def clean_last_name(self):
        return self.cleaned_data['last_name'].strip()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This email is already used by another account.')
        return email

    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        # Only check newly uploaded files (an existing photo has no content_type).
        if photo and hasattr(photo, 'content_type'):
            if photo.size > MAX_PHOTO_SIZE:
                raise forms.ValidationError('Profile photo must be 2 MB or smaller.')
            ext = photo.name.rsplit('.', 1)[-1].lower()
            if ext not in ALLOWED_PHOTO_TYPES:
                raise forms.ValidationError('Only JPG, PNG or WEBP images are allowed.')
        return photo