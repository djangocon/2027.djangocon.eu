FROM docker.io/node:22-alpine

WORKDIR /app

COPY ./package.json ./package-lock.json /app/

RUN --mount=type=cache,target=/root/.npm npm ci

ENV PATH=./node_modules/.bin/:$PATH
