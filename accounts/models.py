from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

# Philippine mobile number: 09XXXXXXXXX or +639XXXXXXXXX
phone_validator = RegexValidator(
    r'^(09\d{9}|\+639\d{9})$',
    'Enter a valid mobile number, e.g. 09171234567 or +639171234567.',
)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = 'STUDENT', 'Student'
        STAFF = 'STAFF', 'Staff'

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    contact_number = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    profile_photo = models.ImageField(upload_to='profile_photos/', blank=True, null=True)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=['STUDENT', 'STAFF']), name='user_role_valid'),
        ]

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_staff_member(self):
        return self.role == self.Role.STAFF

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"