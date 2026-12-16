# RoomieMatch

A roommate-discovery web app: students create a profile and housing preferences, search and filter other profiles, and message potential roommates.

CS-GY 6063, Section I2, Group "Software Engineering I I2 - 2". Instructor: Raz Saremi.

**Group Members: Joyce Fu, Kimberly Tsang, John Yun, Duanxi Zhou

**Hunter Evans was present in Sprints 1-4

**AI-Use Disclosure: ChatGPT (OpenAI, GPT-6), Claude

**Stack (from the Sprint 2 design):** Python, Django (HTML templates + JSON endpoints), PostgreSQL.

**RoomieMatch is currently being run on AWS Lightsail. This is the deployment link: https://roomiematch-web.03yzex83w4hde.us-east-2.cs.amazonlightsail.com/  

**Current Tag Release for live server: https://github.com/kimberlytsang/RoomieMatch/releases/tag/v1.0 

## Run it locally

You need Python 3.12+, Git, and PostgreSQL 14+ installed on your computer (the default setup).

### One-time setup

**1. Get the code and install dependencies**

```bash
git clone https://github.com/kimberlytsang/RoomieMatch.git
cd RoomieMatch
python -m venv .venv
```

Activate the virtual environment:

| Shell | Command |
|---|---|
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows cmd | `.venv\Scripts\activate.bat` |
| Git Bash / macOS / Linux | `source .venv/Scripts/activate` (Git Bash on Windows) or `source .venv/bin/activate` (macOS/Linux) |

If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

```bash
pip install -r requirements.txt
```

**2. Option A: Create the database in PostgreSQL**

Open `psql` (SQL Shell from the Start menu, or `psql -U postgres`), sign in as the `postgres` user, and run:

```sql
CREATE USER roomiematch WITH SUPERUSER PASSWORD 'roomiematch';
CREATE DATABASE roomiematch OWNER roomiematch;
```

The user needs superuser rights because the first migration runs `CREATE EXTENSION citext`. If `roomiematch` already exists as a user, skip the first line.

*Prefer to use your own `postgres` user?* Run only `CREATE DATABASE roomiematch;` and set `DATABASE_URL` in `.env` (step 3) to `postgres://postgres:YOURPASSWORD@localhost:5432/roomiematch`.

*Option B: PostgreSQL in Docker (alternative).* If you have Docker installed and would rather not install PostgreSQL, run this from the project folder instead:

```bash
docker compose up -d db
```

This starts a PostgreSQL 16 container with the database, user and password from step 2 already created (`roomiematch` / `roomiematch`), so you can skip the SQL above and go to step 3. Stop it with `docker compose down` (your data is kept) or `docker compose down -v` (deletes the data). If you use this option, make sure no local PostgreSQL service is using port 5432.

**3. Configure environment variables**

```bash
cp .env.example .env               # Windows PowerShell: Copy-Item .env.example .env
```

The defaults in `.env.example` match the SQL in step 2, so no edits are needed in that case.

**4. Create the tables and load demo data**

```bash
python manage.py migrate
python manage.py seed_demo
```

`migrate` builds the tables from the models (`models.py` in each app folder) and is the only thing that creates the schema. `seed_demo` loads the locations and demo accounts, and is safe to run again.

### Every time you work on the project

1. Activate the virtual environment.
2. Make sure the PostgreSQL service is running (it normally starts with Windows).
3. Start the app:

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000/ . You should see the RoomieMatch home page.

Run `python manage.py migrate` again only after pulling changes that add a migration file.

## Checking the database

To check what is stored (for example, that a registration landed), connect with `psql`:

```bash
psql -U roomiematch -d roomiematch -h localhost
```

The password is `roomiematch` (local development only). On Windows, if `psql` is not recognized, use the full path to the executable, for example `& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U roomiematch -d roomiematch -h localhost` (change `18` to your installed version).

At the `roomiematch=#` prompt:

```sql
SELECT user_id, email, role FROM users;   -- registered accounts
SELECT email, password_hash FROM users;   -- passwords are stored as hashes, never plain text
\dt                                       -- list all tables
\q                                        -- quit
```

Every SQL statement ends with a semicolon. Without psql, you can use Django instead: run `python manage.py shell`, then `from accounts.models import User` and `list(User.objects.values("email", "role"))`.

## Run the tests

```bash
python -m pytest
```

## Demo data

`python manage.py seed_demo` is safe to run repeatedly. It creates:

| Account | Role | Password |
|---|---|---|
| admin@roomiematch.test | App Administrator | DemoPass123! |
| alex@, maya@, sam@, jordan@, taylor@, casey@, riley@ `roomiematch.test` | Seeker (with profile and preferences) | DemoPass123! |

It also loads the list of locations (Manhattan, Brooklyn, Queens, The Bronx, Staten Island, Jersey City, Hoboken). These passwords are for local demos only.

## Configuration

Set in `.env` (see `.env.example`):

| Variable | Meaning |
|---|---|
| `DEBUG` | `True` for local development. When off, HTTPS redirect, secure cookies and HSTS turn on. |
| `SECRET_KEY` | Required when `DEBUG` is off. |
| `ALLOWED_HOSTS` | Comma-separated host names. |
| `DATABASE_URL` | PostgreSQL connection string. |

## Deployment

RoomieMatch is deployed on AWS Lightsail using Docker, Gunicorn, WhiteNoise, and PostgreSQL.

**Live Demo:** [RoomieMatch](https://roomiematch-web.03yzex83w4hde.us-east-2.cs.amazonlightsail.com/)

### Run with Docker

Configure `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, and `DATABASE_URL` in `.env`
using unquoted `KEY=value` entries. For PostgreSQL on your Mac, use
`host.docker.internal` instead of `localhost` and the database's actual port.

```bash
docker build --platform linux/amd64 -t roomiematch .
docker run --platform linux/amd64 --env-file .env -p 127.0.0.1:8000:8000 roomiematch
```

Startup runs migrations, initializes locations, collects static files, and starts Gunicorn.
This local command exposes HTTP only; testing with `DEBUG=False` also requires local HTTPS.
On Lightsail, use `DEBUG=False`, the service hostname in `ALLOWED_HOSTS`, and the private
PostgreSQL URL with `sslmode=require`. Lightsail provides the HTTPS endpoint.
Keep `.env` out of Git and the image; configure AWS runtime variables in Lightsail.

Sources: [Docker Community's Python image](https://hub.docker.com/_/python)
([MIT build files](https://github.com/docker-library/python/blob/master/LICENSE)),
[Gunicorn — Benoît Chesneau and contributors](https://github.com/benoitc/gunicorn) (MIT),
[WhiteNoise — David Evans and contributors](https://whitenoise.readthedocs.io/en/stable/django.html) (MIT),
and [Django — Django Software Foundation](https://docs.djangoproject.com/en/5.2/howto/deployment/) (BSD-3-Clause).
Components are unmodified; retain their bundled copyright and license notices,
including the Python and Debian notices in the base image.

## Troubleshooting

- **`permission denied to create extension "citext"`**: the database user needs superuser rights (or ownership of a database where citext is allowed). Use the SQL in step 2 of the setup (or the Docker option).
- **`connection refused`**: PostgreSQL is not running or `DATABASE_URL` is wrong. Start the PostgreSQL service (or `docker compose up -d db` if you use Docker) and check the user, password and database name in `.env`.
- **`password authentication failed`**: the user or password in `DATABASE_URL` does not match PostgreSQL. Fix `.env` or reset the password in `psql`.
- **`database "roomiematch" does not exist`**: run step 2 of the setup.
- **`No module named 'django'`**: activate the virtual environment and run `pip install -r requirements.txt`.
