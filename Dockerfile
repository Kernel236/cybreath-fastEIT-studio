# CyBreath - fastEIT Studio: the two images of an installation (docker-compose.yml builds both).
#   app    the web server (gunicorn) and the worker of Process, with the tools of the backups and the certificate
#   nginx  HTTPS in front of the app, with the static files of this very version
# The data are never in an image: database and recordings live in the folders of the .env.

FROM python:3.12-slim-trixie AS app
# git: pip installs fastEIT from GitHub; the client of PostgreSQL 17 (backups); age (their encryption); mkcert (the
# certificate of the installation).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git postgresql-client age mkcert \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.24 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# The dependencies alone first: this layer is built again only when pyproject.toml changes.
COPY pyproject.toml ./
RUN uv pip install --system --no-cache -r pyproject.toml --group deploy
COPY . .
# The static files with a hash in their names (app.3f2a1c.css), in /app/staticfiles: the app reads their list,
# nginx serves them (copied into its image below). The variables only let the settings load for this command.
RUN CYBREATH_DEBUG=0 CYBREATH_SECRET_KEY=only-to-collect-the-static-files CYBREATH_HOSTS=build \
    CYBREATH_MEDIA_ROOT=/tmp/media python manage.py collectstatic --noinput
EXPOSE 8000
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["web"]

FROM nginx:1.28-alpine AS nginx
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=app /app/staticfiles /usr/share/nginx/static
