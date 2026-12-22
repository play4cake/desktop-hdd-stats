#!/bin/sh
# Runs once, when the PostgreSQL container makes a new database (docker-entrypoint-initdb.d).
# Makes the read-only login role for Grafana. The service itself gives it SELECT on its tables at every start,
# so the role sees new tables too, but never the hashes of the PC keys.
# For an existing database run the same SQL by hand (see README, "Grafana").
set -eu

if [ -z "${GRAFANA_DB_PASSWORD:-}" ] || [ -z "${GRAFANA_ROLE:-}" ]; then
  echo "init-grafana-role: GRAFANA_DB_PASSWORD or GRAFANA_ROLE is empty, no role for Grafana"
  exit 0
fi

psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v role="$GRAFANA_ROLE" -v pw="$GRAFANA_DB_PASSWORD" -v db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'role', :'pw') \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'role') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'role') \gexec
SQL
echo "init-grafana-role: role ${GRAFANA_ROLE} is ready"
