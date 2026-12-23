# David's image. Built by the deploy from the commit it checked out:
#
#   docker build -t david:<sha> \
#     --build-arg GIT_COMMIT_SHA=<sha> --build-arg GIT_BRANCH=main \
#     --build-arg GIT_COMMIT_MESSAGE="<subject>" --build-arg DEPLOY_ID=<id> .
#
# THE TESTS ARE PART OF THE BUILD. The `test` stage runs ruff and pytest, and
# the final stage copies a marker out of it, so no image exists for a commit
# that is red. A failed build leaves the running container untouched.
#
# Base pinned by digest; bump it by hand (the tag, then the digest of the tag).
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt


FROM base AS test
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt -c constraints.txt
COPY . .
RUN ruff check . && pytest && touch /tests-passed


FROM base
# Depending on the marker is what makes BuildKit run the `test` stage at all.
COPY --from=test /tests-passed /tests-passed
COPY . .

# The only file David writes (see ANTHROPIC_SPEND_FILE in docs/configuration.md).
# Mount a volume on /data to keep the day's spend across restarts and deploys.
RUN mkdir /data && chown 1000:1000 /data
ENV ANTHROPIC_SPEND_FILE=/data/anthropic_spend.json
USER 1000:1000

# `v` reports these (services/version.py). Last, so a new commit reuses every
# layer above.
ARG GIT_COMMIT_SHA=
ARG GIT_BRANCH=
ARG GIT_COMMIT_MESSAGE=
ARG DEPLOY_ID=
ENV GIT_COMMIT_SHA=$GIT_COMMIT_SHA \
    GIT_BRANCH=$GIT_BRANCH \
    GIT_COMMIT_MESSAGE=$GIT_COMMIT_MESSAGE \
    DEPLOY_ID=$DEPLOY_ID

CMD ["python", "david.py"]
