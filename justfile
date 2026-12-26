export COMPOSE_FILE := "compose.yml"

default:
    @just --list

build *args:
    @python3 setup_env.py
    @echo "Building images..."
    @docker compose build {{ args }}

# Start the containers (-V: with the node_modules of the current image, not of the last container).
up:
    @echo "Starting up containers..."
    @docker compose up -d --remove-orphans -V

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

# Delete the local branches that are no longer on GitHub (merged pull requests).
prune-branches:
    #!/usr/bin/env bash
    set -euo pipefail
    git fetch --prune --quiet
    current=$(git branch --show-current)
    for branch in $(git for-each-ref refs/heads --format='%(refname:short)'); do
        if [ "$branch" = main ] || [ "$branch" = "$current" ]; then
            continue
        fi
        if git show-ref --verify --quiet "refs/remotes/origin/$branch"; then
            continue
        fi
        # Only what main already holds is deleted: a branch that was never
        # pushed, or was closed without merging, may be the only copy of its work.
        if git merge-base --is-ancestor "$branch" origin/main; then
            git branch -D "$branch"
        else
            echo "Kept $branch: it has commits that are not in main ('git branch -D $branch' deletes it anyway)."
        fi
    done

collectstatic:
    @docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.production -e DJANGO_SECRET_KEY=collectstatic -e DJANGO_ALLOWED_HOSTS=localhost django python ./manage.py collectstatic --no-input
