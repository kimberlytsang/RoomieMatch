# Docker Official Python image; references and licenses are listed in README.
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBUG=False

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

RUN useradd --create-home app \
    && mkdir -p staticfiles \
    && chown app:app staticfiles
USER app
EXPOSE 8000

# One-node startup: reuse locations without creating demo accounts.
CMD ["sh", "-c", \
     "python manage.py migrate --noinput && \
      python manage.py shell -c 'from accounts.management.commands.seed_demo import LOCATIONS; from profiles.models import Location; [Location.objects.get_or_create(city=city, state=state) for city, state in LOCATIONS]' && \
      python manage.py collectstatic --noinput && \
      exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --access-logfile -"]
