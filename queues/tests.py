from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import QueueTicket, Service


class QueueTestBase(TestCase):
    """Common data: one staff, two students, one open and one closed service."""

    password = 'TestPass123!'

    def setUp(self):
        self.staff = User.objects.create_user('staff1', 'staff1@test.com', self.password, role=User.Role.STAFF, first_name='Sam')
        self.student = User.objects.create_user('student1', 'student1@test.com', self.password, first_name='Juan', last_name='Dela Cruz')
        self.other = User.objects.create_user('student2', 'student2@test.com', self.password, first_name='Maria', last_name='Santos')
        self.reg = Service.objects.create(name='Registrar Document Request', code='REG', office='Registrar', created_by=self.staff)
        self.closed = Service.objects.create(name='Library Clearance', code='LIB', office='Library', is_open=False, created_by=self.staff)

    def login(self, user):
        self.client.login(username=user.username, password=self.password)

    def join(self, user, service=None, purpose='Request copy of TOR'):
        self.login(user)
        return self.client.post(reverse('join_queue', args=[(service or self.reg).pk]), {'purpose': purpose}, follow=True)

    def make_ticket(self, user, number=1, status=QueueTicket.Status.WAITING, days_ago=0, service=None):
        return QueueTicket.objects.create(
            service=service or self.reg, student=user, number=number, purpose='Some purpose',
            status=status, queue_date=timezone.localdate() - timedelta(days=days_ago),
        )


class JoinQueueTests(QueueTestBase):
    def test_join_queue_valid_input_creates_ticket(self):
        response = self.join(self.student)
        ticket = QueueTicket.objects.get(student=self.student)
        self.assertEqual(ticket.ticket_code, 'REG-001')
        self.assertEqual(ticket.status, QueueTicket.Status.WAITING)
        self.assertRedirects(response, reverse('ticket_detail', args=[ticket.pk]))
        self.assertContains(response, 'Your number is REG-001')

    def test_join_queue_short_purpose_is_rejected(self):
        response = self.join(self.student, purpose='abc')
        self.assertContains(response, 'at least 5 characters')
        self.assertFalse(QueueTicket.objects.exists())

    def test_join_queue_empty_purpose_is_rejected(self):
        response = self.join(self.student, purpose='   ')
        self.assertContains(response, 'This field is required')
        self.assertFalse(QueueTicket.objects.exists())

    def test_cannot_join_closed_service(self):
        response = self.join(self.student, service=self.closed, purpose='Library clearance')
        self.assertContains(response, 'currently closed')
        self.assertFalse(QueueTicket.objects.exists())

    def test_only_one_active_ticket_per_service_per_day(self):
        self.join(self.student)
        response = self.join(self.student, purpose='Second request here')
        self.assertContains(response, 'already have an active ticket')
        self.assertEqual(QueueTicket.objects.filter(student=self.student).count(), 1)

    def test_database_blocks_duplicate_active_ticket(self):
        self.make_ticket(self.student, number=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_ticket(self.student, number=2)

    def test_queue_numbers_are_never_reused_after_delete(self):
        """Regression test for PD2 ISS-01."""
        self.join(self.student)
        ticket = QueueTicket.objects.get(student=self.student)
        self.client.post(reverse('ticket_cancel', args=[ticket.pk]))
        self.client.post(reverse('ticket_delete', args=[ticket.pk]))
        self.assertFalse(QueueTicket.objects.exists())
        self.join(self.student, purpose='Request again please')
        self.assertEqual(QueueTicket.objects.get(student=self.student).ticket_code, 'REG-002')

    def test_position_and_now_serving_are_shown(self):
        first = self.make_ticket(self.other, number=1, status=QueueTicket.Status.SERVING)
        mine = self.make_ticket(self.student, number=2)
        self.login(self.student)
        response = self.client.get(reverse('ticket_detail', args=[mine.pk]))
        self.assertEqual(mine.position, 1)
        self.assertContains(response, first.ticket_code)
        self.assertContains(response, 're next!')


class AccessControlTests(QueueTestBase):
    def test_queue_pages_require_login(self):
        ticket = self.make_ticket(self.student)
        urls = [
            reverse('service_list'), reverse('my_tickets'), reverse('join_queue', args=[self.reg.pk]),
            reverse('ticket_detail', args=[ticket.pk]), reverse('ticket_edit', args=[ticket.pk]),
            reverse('service_manage_list'), reverse('queue_board', args=[self.reg.pk]),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response.url.startswith(reverse('login')), url)

    def test_student_cannot_view_another_students_ticket(self):
        ticket = self.make_ticket(self.other)
        self.login(self.student)
        response = self.client.get(reverse('ticket_detail', args=[ticket.pk]))
        self.assertEqual(response.status_code, 404)

    def test_student_cannot_edit_or_cancel_another_students_ticket(self):
        ticket = self.make_ticket(self.other)
        self.login(self.student)
        r1 = self.client.post(reverse('ticket_edit', args=[ticket.pk]), {'purpose': 'Hacked purpose'})
        r2 = self.client.post(reverse('ticket_cancel', args=[ticket.pk]))
        self.assertEqual((r1.status_code, r2.status_code), (404, 404))
        ticket.refresh_from_db()
        self.assertEqual(ticket.purpose, 'Some purpose')
        self.assertEqual(ticket.status, QueueTicket.Status.WAITING)

    def test_student_cannot_delete_another_students_ticket(self):
        ticket = self.make_ticket(self.other, status=QueueTicket.Status.COMPLETED)
        self.login(self.student)
        response = self.client.post(reverse('ticket_delete', args=[ticket.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(QueueTicket.objects.filter(pk=ticket.pk).exists())

    def test_student_blocked_from_staff_actions(self):
        self.login(self.student)
        response = self.client.post(reverse('service_create'), {'name': 'Fake Service', 'code': 'FAK', 'office': 'X'}, follow=True)
        self.assertContains(response, 'do not have permission')
        self.assertFalse(Service.objects.filter(code='FAK').exists())
        self.make_ticket(self.other)
        self.client.post(reverse('call_next', args=[self.reg.pk]))
        self.assertFalse(QueueTicket.objects.filter(status=QueueTicket.Status.SERVING).exists())

    def test_staff_blocked_from_student_join(self):
        self.login(self.staff)
        response = self.client.get(reverse('join_queue', args=[self.reg.pk]), follow=True)
        self.assertRedirects(response, reverse('staff_dashboard'))
        self.assertContains(response, 'do not have permission')

    def test_invalid_id_shows_custom_404_page(self):
        self.login(self.student)
        response = self.client.get(reverse('ticket_detail', args=[99999]))
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertContains(response, 'Page not found', status_code=404)


class TicketUpdateDeleteTests(QueueTestBase):
    def test_edit_purpose_valid(self):
        ticket = self.make_ticket(self.student)
        self.login(self.student)
        response = self.client.post(reverse('ticket_edit', args=[ticket.pk]), {'purpose': 'Request 2 copies of TOR'}, follow=True)
        self.assertContains(response, 'Your ticket was updated.')
        ticket.refresh_from_db()
        self.assertEqual(ticket.purpose, 'Request 2 copies of TOR')

    def test_cancel_requires_post(self):
        ticket = self.make_ticket(self.student)
        self.login(self.student)
        response = self.client.get(reverse('ticket_cancel', args=[ticket.pk]))
        self.assertEqual(response.status_code, 405)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, QueueTicket.Status.WAITING)

    def test_cancel_waiting_ticket(self):
        ticket = self.make_ticket(self.student)
        self.login(self.student)
        response = self.client.post(reverse('ticket_cancel', args=[ticket.pk]), follow=True)
        self.assertContains(response, 'was cancelled')
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, QueueTicket.Status.CANCELLED)

    def test_active_ticket_cannot_be_deleted(self):
        ticket = self.make_ticket(self.student)
        self.login(self.student)
        response = self.client.post(reverse('ticket_delete', args=[ticket.pk]), follow=True)
        self.assertContains(response, 'Cancel it first')
        self.assertTrue(QueueTicket.objects.filter(pk=ticket.pk).exists())

    def test_delete_asks_for_confirmation_then_deletes_on_post(self):
        ticket = self.make_ticket(self.student, status=QueueTicket.Status.COMPLETED)
        self.login(self.student)
        response = self.client.get(reverse('ticket_delete', args=[ticket.pk]))
        self.assertContains(response, 'Yes, remove')
        self.assertTrue(QueueTicket.objects.filter(pk=ticket.pk).exists())
        response = self.client.post(reverse('ticket_delete', args=[ticket.pk]), follow=True)
        self.assertContains(response, 'removed from your history')
        self.assertFalse(QueueTicket.objects.filter(pk=ticket.pk).exists())

    def test_old_unserved_tickets_expire(self):
        """Regression test for PD2 ISS-02."""
        old = self.make_ticket(self.student, days_ago=1)
        self.login(self.student)
        self.client.get(reverse('my_tickets'))
        old.refresh_from_db()
        self.assertEqual(old.status, QueueTicket.Status.EXPIRED)


class StaffQueueTests(QueueTestBase):
    def test_call_next_complete_and_skip(self):
        t1 = self.make_ticket(self.student, number=1)
        t2 = self.make_ticket(self.other, number=2)
        self.login(self.staff)
        self.client.post(reverse('call_next', args=[self.reg.pk]))
        t1.refresh_from_db()
        self.assertEqual((t1.status, t1.served_by), (QueueTicket.Status.SERVING, self.staff))
        self.client.post(reverse('ticket_finish', args=[t1.pk, 'complete']))
        self.client.post(reverse('call_next', args=[self.reg.pk]))
        self.client.post(reverse('ticket_finish', args=[t2.pk, 'skip']))
        t1.refresh_from_db(); t2.refresh_from_db()
        self.assertEqual((t1.status, t2.status), (QueueTicket.Status.COMPLETED, QueueTicket.Status.SKIPPED))

    def test_cannot_call_next_while_someone_is_served(self):
        self.make_ticket(self.student, number=1, status=QueueTicket.Status.SERVING)
        self.make_ticket(self.other, number=2)
        self.login(self.staff)
        response = self.client.post(reverse('call_next', args=[self.reg.pk]), follow=True)
        self.assertContains(response, 'Finish REG-001 first')
        self.assertEqual(QueueTicket.objects.filter(status=QueueTicket.Status.SERVING).count(), 1)

    def test_invalid_finish_action_returns_404(self):
        ticket = self.make_ticket(self.student, status=QueueTicket.Status.SERVING)
        self.login(self.staff)
        response = self.client.post(reverse('ticket_finish', args=[ticket.pk, 'explode']))
        self.assertEqual(response.status_code, 404)


class ServiceManagementTests(QueueTestBase):
    def test_create_service_valid(self):
        self.login(self.staff)
        response = self.client.post(reverse('service_create'), {
            'name': 'Cashier Payment', 'code': 'csh', 'office': 'Cashier', 'description': 'Pay fees', 'is_open': 'on',
        }, follow=True)
        self.assertContains(response, 'was created')
        service = Service.objects.get(name='Cashier Payment')
        self.assertEqual((service.code, service.created_by), ('CSH', self.staff))

    def test_create_service_invalid_input(self):
        self.login(self.staff)
        response = self.client.post(reverse('service_create'), {'name': 'registrar document request', 'code': 'r1', 'office': ''})
        self.assertContains(response, 'A service with this name already exists.')
        self.assertContains(response, 'capital letters')
        self.assertContains(response, 'This field is required')
        self.assertEqual(Service.objects.count(), 2)

    def test_service_with_records_cannot_be_deleted(self):
        self.make_ticket(self.student, status=QueueTicket.Status.COMPLETED)
        self.login(self.staff)
        response = self.client.post(reverse('service_delete', args=[self.reg.pk]), follow=True)
        self.assertContains(response, 'cannot be deleted')
        self.assertTrue(Service.objects.filter(pk=self.reg.pk).exists())

    def test_service_delete_needs_post(self):
        self.login(self.staff)
        response = self.client.get(reverse('service_delete', args=[self.closed.pk]))
        self.assertContains(response, 'Yes, delete')
        self.assertTrue(Service.objects.filter(pk=self.closed.pk).exists())
        self.client.post(reverse('service_delete', args=[self.closed.pk]))
        self.assertFalse(Service.objects.filter(pk=self.closed.pk).exists())