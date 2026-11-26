
#!/usr/bin/env bash

set -Eeuo pipefail

echo "=========================================="
echo "POSTGRESQL PRIMARY INITIALIZATION"
echo "=========================================="

# Validate required environment variables
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${APP_DB_USER:?APP_DB_USER is required}"
: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required}"
: "${REPLICATION_USER:?REPLICATION_USER is required}"
: "${REPLICATION_PASSWORD:?REPLICATION_PASSWORD is required}"

# Create application and replication roles
psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --set=app_user="$APP_DB_USER" \
    --set=app_password="$APP_DB_PASSWORD" \
    --set=replication_user="$REPLICATION_USER" \
    --set=replication_password="$REPLICATION_PASSWORD" <<'SQL'

-- Create application user if it does not exist
SELECT format(
    'CREATE ROLE %I WITH LOGIN PASSWORD %L',
    :'app_user',
    :'app_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'app_user'
)
\gexec

-- Create replication user if it does not exist
SELECT format(
    'CREATE ROLE %I WITH LOGIN REPLICATION PASSWORD %L',
    :'replication_user',
    :'replication_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'replication_user'
)
\gexec

-- Grant database connection
SELECT format(
    'GRANT CONNECT ON DATABASE %I TO %I',
    current_database(),
    :'app_user'
)
\gexec

-- Grant schema access
SELECT format(
    'GRANT USAGE ON SCHEMA public TO %I',
    :'app_user'
)
\gexec

-- Grant access to existing tables
SELECT format(
    'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO %I',
    :'app_user'
)
\gexec

-- Grant access to existing sequences
SELECT format(
    'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO %I',
    :'app_user'
)
\gexec

-- Set default permissions for future tables
SELECT format(
    'ALTER DEFAULT PRIVILEGES IN SCHEMA public
     GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I',
    :'app_user'
)
\gexec

-- Set default permissions for future sequences
SELECT format(
    'ALTER DEFAULT PRIVILEGES IN SCHEMA public
     GRANT USAGE, SELECT ON SEQUENCES TO %I',
    :'app_user'
)
\gexec

SQL

# Allow replication connections from Docker network
REPLICATION_RULE="host replication ${REPLICATION_USER} 0.0.0.0/0 scram-sha-256"

if ! grep -Fqx "$REPLICATION_RULE" "$PGDATA/pg_hba.conf"; then
    printf '%s\n' "$REPLICATION_RULE" >> "$PGDATA/pg_hba.conf"
fi

echo "=========================================="
echo "PRIMARY INITIALIZATION COMPLETED"
echo "Application user : ${APP_DB_USER}"
echo "Replication user : ${REPLICATION_USER}"
echo "Database         : ${POSTGRES_DB}"
echo "=========================================="
