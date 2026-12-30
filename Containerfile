# EN: desktop-hdd-stats server: SMART reports of home PCs -> PostgreSQL, Prometheus /metrics, Telegram.
#     docker build -f Containerfile -t desktop-hdd-stats .   (or: podman build -t desktop-hdd-stats .)
#   The unit tests (server and agent) run during the build: if they fail, there is no image.
#   The PostgreSQL integration test is skipped here (it needs HDD_TEST_PG, see the README).
# RU: Сервер desktop-hdd-stats: отчёты SMART домашних ПК -> PostgreSQL, Prometheus /metrics, Telegram.
#     docker build -f Containerfile -t desktop-hdd-stats .   (или: podman build -t desktop-hdd-stats .)
#   Юнит-тесты (сервера и агента) идут во время сборки: если они не прошли, образа не будет.
#   Интеграционный тест с PostgreSQL здесь пропускается (ему нужна HDD_TEST_PG, см. README).
FROM docker.io/library/python:3.15-alpine

LABEL org.opencontainers.image.title="desktop-hdd-stats" \
      org.opencontainers.image.description="SMART monitoring of home PCs: agent reports -> PostgreSQL, Prometheus metrics, Telegram alerts" \
      org.opencontainers.image.source="https://github.com/play4cake/desktop-hdd-stats" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=UTC

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY hddstats ./hddstats
COPY agent ./agent
COPY tests ./tests
RUN python -m unittest -q && rm -rf tests agent

# EN: 65534 = nobody: nothing is written to disk (everything is in PostgreSQL), root is not needed.
# RU: 65534 = nobody: на диск ничего не пишется (всё в PostgreSQL), root не нужен.
USER 65534:65534
EXPOSE 8088/tcp 9888/tcp
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-m", "hddstats", "healthcheck"]
ENTRYPOINT ["python", "-m", "hddstats"]
CMD ["run"]
