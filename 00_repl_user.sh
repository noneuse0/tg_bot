#!/bin/bash
set -e

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  until gosu postgres pg_basebackup --pgdata=$PGDATA -R --slot=replication_slot --host=$DB_REPL_HOST --port=$DB_REPL_PORT
  do
    echo "Waiting for primary..."
    sleep 2
  done
  echo "Backup done, starting replica…"
  chmod 0700 "$PGDATA"
else
  echo "Replica data already exists"
fi

exec gosu postgres postgres

