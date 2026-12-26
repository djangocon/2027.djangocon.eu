FROM python:3.14-slim-bookworm

ARG BUILD_ENVIRONMENT=local
ARG APP_HOME=/app

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV BUILD_ENV=${BUILD_ENVIRONMENT}

WORKDIR ${APP_HOME}

# git: pre-commit runs in this image.
# libfribidi0: Pillow kerns text (raqm) only when it finds FriBiDi. Without it,
#   the share cards fetch_schedule draws differ from the ones CI draws.
# libatomic1: the Node.js pre-commit downloads for prettier does not start
#   without it.
RUN apt-get update && apt-get install --no-install-recommends -y \
  git \
  libfribidi0 \
  libatomic1 \
  && rm -rf /var/lib/apt/lists/*

# Every package comes as a wheel, so the image needs no compiler. If a new one
# has none for this platform, --only-binary stops the build and says so.
COPY ./requirements /requirements
RUN --mount=type=cache,target=/root/.cache/pip \
  pip install --only-binary=:all: -r /requirements/${BUILD_ENVIRONMENT}.txt

COPY ./compose/django/start /start
RUN sed -i 's/\r$//g' /start && chmod +x /start

COPY . ${APP_HOME}
