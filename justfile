export COMPOSE_FILE := "compose.yml"

default:
    @just --list

build *args:
    @python3 setup_env.py
    @echo "Building images..."
    @docker compose build {{ args }}

up:
    @echo "Starting up containers..."
    @docker compose up -d --remove-orphans

down:
    @echo "Stopping containers..."
    @docker compose down

prune *args:
    @echo "Killing containers and removing volumes..."
    @docker compose down -v {{ args }}

logs *args:
    @docker compose logs -f {{ args }}

manage +args:
    @docker compose run --rm django python ./manage.py {{ args }}

shell:
    @docker compose run --rm django bash

pytest *args:
    @docker compose run --rm django pytest {{ args }}

lint:
    @docker compose run --rm --no-deps django pre-commit run --all-files

schedule *args:
    @docker compose run --rm --no-deps django python ./manage.py fetch_schedule {{ args }}

assets:
    @docker compose run --rm --no-deps node npm run build

collectstatic:
    @docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.production -e DJANGO_SECRET_KEY=collectstatic -e DJANGO_ALLOWED_HOSTS=localhost django python ./manage.py collectstatic --no-input
