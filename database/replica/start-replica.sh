
#!/usr/bin/env bash

set -Eeuo pipefail

echo "=========================================="
echo "POSTGRESQL READ-REPLICA STARTUP"
echo "=========================================="

# Validate required environment variables
: "${PGDATA:?PGDATA is required}"
: "${PRIMARY_HOST:?PRIMARY_HOST is required}"
: "${PRIMARY_PORT:?PRIMARY_PORT is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${REPLICATION_USER:?REPLICATION_USER is required}"
: "${REPLICATION_PASSWORD:?REPLICATION_PASSWORD is required}"

# Create password file for replication connections
create_pgpass() {
    printf '%s:%s:%s:%s:%s\n' \
        "$PRIMARY_HOST" \
        "$PRIMARY_PORT" \
        '*' \
        "$REPLICATION_USER" \
        "$REPLICATION_PASSWORD" \
        > "$PGDATA/.pgpass"

    chmod 0600 "$PGDATA/.pgpass"
    export PGPASSFILE="$PGDATA/.pgpass"
}

# Check replica initialization status
if [ ! -s "$PGDATA/PG_VERSION" ]; then

    echo "Replica data directory is empty."

    mkdir -p "$PGDATA"

    echo "Waiting for PostgreSQL Primary..."

    until pg_isready \
        -h "$PRIMARY_HOST" \
        -p "$PRIMARY_PORT" \
        -U "$REPLICATION_USER" \
        -d "$POSTGRES_DB"; do

        echo "Primary is not ready. Retrying in 3 seconds..."
        sleep 3
    done

    echo "Primary is available."

    echo "Cleaning replica data directory..."

    find "$PGDATA" \
        -mindepth 1 \
        -maxdepth 1 \
        -exec rm -rf {} +

    export PGPASSWORD="$REPLICATION_PASSWORD"

    echo "Running initial database synchronization..."

    pg_basebackup \
        -h "$PRIMARY_HOST" \
        -p "$PRIMARY_PORT" \
        -U "$REPLICATION_USER" \
        -D "$PGDATA" \
        -Fp \
        -Xs \
        -P \
        -R

    unset PGPASSWORD

    create_pgpass

    chmod 0700 "$PGDATA"

    echo "Initial replication setup completed."

else

    echo "Existing replica data detected."

    # Ensure password file exists for replication
    create_pgpass

    echo "Using existing replica data."

fi

echo "=========================================="
echo "STARTING POSTGRESQL STANDBY"
echo "=========================================="

exec /usr/local/bin/docker-entrypoint.sh postgres
