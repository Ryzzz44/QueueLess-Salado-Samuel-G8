from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountTests(TestCase):
    password = 'TestPass123!'

    def setUp(self):
        self.student = User.objects.create_user('student1', 'student1@test.com', self.password, first_name='Juan', last_name='Dela Cruz')
        self.staff = User.objects.create_user('staff1', 'staff1@test.com', self.password, role=User.Role.STAFF, first_name='Sam')

    def register(self, **overrides):
        data = {
            'username': 'newuser', 'first_name': 'New', 'last_name': 'User', 'email': 'new@test.com',
            'contact_number': '09171234567', 'password1': 'StrongPass123!', 'password2': 'StrongPass123!',
        }
        data.update(overrides)
        return self.client.post(reverse('register'), data, follow=True)

    def test_register_valid_creates_student_with_hashed_password(self):
        response = self.register()
        self.assertContains(response, 'Account created successfully')
        user = User.objects.get(username='newuser')
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertNotEqual(user.password, 'StrongPass123!')
        self.assertTrue(user.check_password('StrongPass123!'))

    def test_register_rejects_bad_input(self):
        response = self.register(email='Student1@test.com', password2='Different123!', contact_number='12345')
        self.assertContains(response, 'An account with this email already exists.')
        self.assertContains(response, 'didn')  # "The two password fields didn't match."
        self.assertContains(response, 'valid mobile number')
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_login_with_wrong_password_shows_error(self):
        response = self.client.post(reverse('login'), {'username': 'student1', 'password': 'wrong'})
        self.assertContains(response, 'Invalid username or password')

    def test_logout_requires_post(self):
        self.client.login(username='student1', password=self.password)
        self.client.get(reverse('logout'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)  # still logged in
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 302)  # logged out

    def test_dashboard_redirects_by_role_and_blocks_other_role(self):
        self.client.login(username='staff1', password=self.password)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('staff_dashboard'))
        response = self.client.get(reverse('student_dashboard'), follow=True)
        self.assertRedirects(response, reverse('staff_dashboard'))

    def test_profile_edit_updates_only_own_account(self):
        self.client.login(username='student1', password=self.password)
        response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Juanito', 'last_name': 'Dela Cruz', 'email': 'student1@test.com', 'contact_number': '09181234567',
        }, follow=True)
        self.assertContains(response, 'Your profile has been updated.')
        self.student.refresh_from_db(); self.staff.refresh_from_db()
        self.assertEqual(self.student.first_name, 'Juanito')
        self.assertEqual(self.staff.first_name, 'Sam')

    def test_profile_photo_must_be_an_allowed_image(self):
        self.client.login(username='student1', password=self.password)
        bad = SimpleUploadedFile('notes.txt', b'not an image', content_type='text/plain')
        response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Juan', 'last_name': 'Dela Cruz', 'email': 'student1@test.com', 'profile_photo': bad,
        })
        self.assertContains(response, 'Please correct the errors below.')
        self.student.refresh_from_db()
        self.assertFalse(self.student.profile_photo)