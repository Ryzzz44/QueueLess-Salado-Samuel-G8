# QueueLess

QueueLess is a virtual queue-management web app for school services (document requests, payments, and other transactions). Students join a queue online, get a queue number, and track their position instead of waiting in a physical line. Staff manage services and move the queue along.

**Proponent:** Salado, Samuel O. · IT317 · G8

## Live Deployment

**Deployment Link:** https://queueless-salado-g8.onrender.com

**GitHub Repository:** https://github.com/Ryzzz44/QueueLess-Salado-Samuel-G8

> Hosted on Render's free plan. If the site has been idle, the first page load can take up to about a minute while the server wakes up.

### Test Accounts

These are test-only accounts for checking the deployed app.

| Role    | Username       | Password      | What you can do                                         |
| ------- | -------------- | ------------- | ------------------------------------------------------- |
| Student | `student_test` | `QLqueue2026` | Join a queue, track your ticket, edit/cancel, history   |
| Staff   | `staff_test`   | `QLserve2026` | Manage services, open/close queues, call next, complete |

Sample services already in the database: **Registrar Document Request (REG)**, **Cashier Payment (CSH)**, **Library Clearance (LIB)**.

## Tech Stack

- Full-stack Django 6.1 (Django templates + Bootstrap 5)
- PostgreSQL via Supabase (Session pooler)
- Django built-in authentication (hashed passwords)
- Deployment: Render (gunicorn + WhiteNoise for static files)

## Core Feature (Project Development 2): Virtual Queue

A full vertical slice: models and migrations in PostgreSQL/Supabase, Django views/forms/URLs, and templates.

### Student

- **Join a queue:** pick an open service, enter a purpose, and get a number such as `REG-001`
- **Track the queue:** see your position, how many are ahead, and the number now being served (auto-refreshes)
- **Edit** the purpose of a waiting ticket, or **cancel** it
- **My Tickets:** active tickets and history; **remove** finished tickets from your history

### Staff

- **Manage services:** create, edit, delete, and open/close services (e.g. Registrar, Cashier)
- **Queue board:** see who is waiting, **Call Next**, then **Complete** or **Skip**
- **Dashboard:** waiting and served counts for today, and the status of each queue

### Business rules and validation

- Required fields, purpose of at least 5 characters, service code of 2–5 capital letters, unique service name and code
- Students can only join **open** services and can hold only **one active ticket per service per day**
- Queue numbers are given out in order per service per day and are **never reused**, even if a ticket is deleted
- Only one ticket can be "Now Serving" per service; staff must complete or skip it before calling the next
- Only **waiting** tickets can be edited or cancelled; only **finished** tickets can be removed
- A service with queue records cannot be deleted; it can be closed instead
- Tickets from previous days that were never served are marked **Expired** automatically

### Access control

- All pages require login; logged-out users are sent to the login page
- Student-only and staff-only pages are blocked for the other role
- Students can only view and change **their own** tickets (others return 404); staff can view all tickets

### Data model

| Model             | Key fields                                                   | Relationships                                             |
| ----------------- | ------------------------------------------------------------ | --------------------------------------------------------- |
| `User` (accounts) | username, email, role (Student/Staff), contact number, photo | —                                                         |
| `Service`         | name, code, office, description, is_open                     | `created_by` → User                                       |
| `QueueTicket`     | number, queue_date, purpose, status, timestamps              | `student` → User, `service` → Service, `served_by` → User |

## Hardening (Project Development 3)

- **Error handling:** custom 404, 403 and 500 pages; invalid IDs use `get_object_or_404`
- **Security:** every queue view requires login and checks the role in the view; students can only access their own tickets; delete and update actions are POST-only with CSRF tokens; `SECRET_KEY`, `DEBUG` and `ALLOWED_HOSTS` come from environment variables
- **Data integrity:** database constraints (one active ticket per student per service per day, ticket number ≥ 1, valid status and role), validators on all form fields, `transaction.atomic()` with row locking for queue numbers, redirect after every POST
- **Fixed PD2 issues:** old unserved tickets now expire automatically (ISS-02), dashboard badge layout (ISS-05), profile photos served when `DEBUG=False` (ISS-04)

## Deployment (Project Development 4)

- `DEBUG=False` in production; `SECRET_KEY` and `DATABASE_URL` are environment variables on Render, never committed
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` include the Render domain (also added automatically from `RENDER_EXTERNAL_HOSTNAME`)
- HTTPS enforced: HTTP redirects to HTTPS, secure session and CSRF cookies, HSTS
- Static files served by **WhiteNoise** (`collectstatic` runs during the build)
- App served by **gunicorn**; all migrations applied on every deploy

### Deployment Steps (Render + Supabase)

1. Push the final code to the `main` branch on GitHub.
2. In Supabase, open **Connect → Session pooler** and copy the URI connection string (replace the password placeholder with your database password).
3. On [render.com](https://render.com), sign in with GitHub and choose **New → Web Service**, then connect this repository.
4. Settings:
   - **Branch:** `main`
   - **Language:** Python 3 (version pinned in `.python-version`)
   - **Region:** Singapore
   - **Build Command:** `bash build.sh`
   - **Start Command:** `gunicorn queueless.wsgi:application`
   - **Instance Type:** Free
5. Add environment variables:

   | Key                    | Value                                           |
   | ---------------------- | ----------------------------------------------- |
   | `SECRET_KEY`           | a new random key (Render's **Generate** button) |
   | `DEBUG`                | `False`                                         |
   | `DATABASE_URL`         | the Supabase Session pooler URI                 |
   | `ALLOWED_HOSTS`        | `queueless-salado-g8.onrender.com`              |
   | `CSRF_TRUSTED_ORIGINS` | `https://queueless-salado-g8.onrender.com`      |

6. Click **Deploy web service**. `build.sh` installs packages, runs `collectstatic`, and applies migrations.
7. Every new push to `main` redeploys automatically.

**Known limitation:** Render's free plan does not keep uploaded files between deploys, so profile photos uploaded on the live site may disappear after a redeploy.

## Standard Features (Project Development 1)

- Registration with validation and hashed passwords
- Login / logout with protected pages
- Role-based dashboards (Student and Staff)
- User profile view and edit

Public registration creates **Student** accounts. **Staff** accounts are created by an administrator in the Django admin (`/admin/`) by setting Role = Staff.

## Local Setup

Requires **Python 3.12 or newer**.

```bash
git clone https://github.com/Ryzzz44/QueueLess-Salado-Samuel-G8.git
cd QueueLess-Salado-Samuel-G8
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your own values (Supabase **Session pooler** connection string), then:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py shell -c "from accounts.models import User; User.objects.filter(username='admin').update(role='STAFF')"
python manage.py runserver
```

Open http://127.0.0.1:8000/

## Running the Tests

The project has **35 automated tests** (`accounts/tests.py` and `queues/tests.py`) covering valid and invalid input, login-required pages, role-based access, blocked access to other users' records, POST-only actions, confirmation before delete, business rules, and regression tests for PD2 issues.

```bash
venv\Scripts\activate
python manage.py test
```

Expected result:

```
Ran 35 tests in 0.5s
OK
```

Tests run on a temporary in-memory database, so they are fast and **never change your Supabase data**. To run them against PostgreSQL instead, set `TEST_WITH_POSTGRES=True` in `.env`.

## Documentation

- `docs/QueueLess-Salado-Samuel-G8-PD2.pdf`: Project Development 2 report
- `docs/QueueLess-Salado-Samuel-G8-PD3.pdf`: Project Development 3 report
- `docs/QueueLess-Salado-Samuel-G8-SDD.pdf`: Final SRS/SDD

## Branching

- `main`: stable code only (deployed to Render)
- `develop`: integration branch
- PD2: `feature/service-management`, `feature/virtual-queue`
- PD3: `fix/pd2-issues`, `hardening/validation-security`, `test/core-feature-tests`
- PD4: `deploy/production-settings`, `deploy/final-docs`
- All work branches are merged into `develop` through pull requests, and `develop` into `main` at the end of each increment
