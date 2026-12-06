FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git patch less ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# Baseline: exact upstream commit the task is defined against.
RUN git init -q . \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git checkout -q FETCH_HEAD \
    && rm -rf .git
# Pristine copy of the tests, used by the verifier to undo any tampering.
RUN cp -r /app/tests /opt/pristine_tests
RUN pip install --no-cache-dir -e . pytest==9.2.0 pytest-xdist==3.8.0 \
    && git init -q . && git add -A \
    && git -c user.name=task -c user.email=task@example.com commit -qm "Task starting state"
