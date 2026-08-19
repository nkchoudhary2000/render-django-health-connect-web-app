import os
import re
import json
import psycopg2
import psycopg2.extras
import datetime
from typing import List, Dict, Any, Optional
from django.conf import settings
from django.utils import timezone
from django.db import connection as local_connection
from .models import IngestedTableMetadata, IngestionBatch
from .migrator import SQLITE_TO_PG_MAP, clean_identifier

class NeonCloudSyncService:
    def __init__(self, user, neon_url: Optional[str] = None):
        self.user = user
        self.neon_url = neon_url or os.getenv('DATABASE_URL') or getattr(settings, 'DATABASE_URL', '')
        self.log_entries: List[str] = []

    def get_neon_connection(self):
        if not self.neon_url:
            raise ValueError("Neon DATABASE_URL is not configured in .env or settings.")
        return psycopg2.connect(self.neon_url)

    def _coerce_value_for_pg(self, val: Any, pg_type: str) -> Any:
        if val is None:
            return None

        if isinstance(val, str):
            val = val.replace('\x00', '').strip()
            if val == '' and pg_type in ('BIGINT', 'INTEGER', 'DOUBLE PRECISION', 'NUMERIC', 'TIMESTAMPTZ', 'TIMESTAMP', 'DATE', 'BOOLEAN'):
                return None

        if pg_type in ('TIMESTAMPTZ', 'TIMESTAMP', 'DATE'):
            if isinstance(val, (int, float)):
                try:
                    return datetime.datetime.fromtimestamp(val / 1000.0 if val > 1e11 else val, tz=datetime.timezone.utc)
                except Exception:
                    return None
            elif isinstance(val, str):
                if val.isdigit():
                    try:
                        n = int(val)
                        return datetime.datetime.fromtimestamp(n / 1000.0 if n > 1e11 else n, tz=datetime.timezone.utc)
                    except Exception:
                        pass
                try:
                    from dateutil import parser as date_parser
                    return date_parser.parse(val)
                except Exception:
                    return None

        elif pg_type in ('BIGINT', 'INTEGER'):
            try:
                return int(float(val)) if isinstance(val, (int, float, str)) else None
            except Exception:
                return None

        elif pg_type in ('DOUBLE PRECISION', 'NUMERIC'):
            try:
                return float(val)
            except Exception:
                return None

        elif pg_type == 'BOOLEAN':
            if isinstance(val, bool):
                return val
            if isinstance(val, (int, float)):
                return bool(val)
            if isinstance(val, str):
                return val.lower() in ('1', 'true', 't', 'yes', 'y')

        elif pg_type == 'BYTEA':
            if isinstance(val, (bytes, bytearray)):
                return bytes(val)
            if isinstance(val, str):
                return val.encode('utf-8')

        elif pg_type == 'JSONB':
            if isinstance(val, (dict, list)):
                return json.dumps(val)
            if isinstance(val, str):
                try:
                    json.loads(val)
                    return val
                except Exception:
                    return json.dumps(val)

        return str(val) if val is not None else None

    def sync_table(self, table_meta: IngestedTableMetadata) -> int:
        """
        Syncs a single table from local database to Neon PostgreSQL.
        """
        pg_table = table_meta.pg_table_name
        cols = table_meta.columns_schema

        # 1. Fetch rows from local table
        clean_cols = [c['clean_name'] for c in cols]
        select_clause = ', '.join([f'"{c}"' for c in clean_cols])

        local_rows = []
        try:
            with local_connection.cursor() as cur:
                cur.execute(f'SELECT {select_clause} FROM "{pg_table}" WHERE "__user_id" = ?', [self.user.id])
                local_rows = cur.fetchall()
        except Exception:
            # Table might have been created without local prefix in sqlite or directly
            try:
                with local_connection.cursor() as cur:
                    cur.execute(f'SELECT {select_clause} FROM "{pg_table}"')
                    local_rows = cur.fetchall()
            except Exception as e:
                raise RuntimeError(f"Could not read local table '{pg_table}': {str(e)}")

        # 2. Connect to Neon and create table & indexes
        neon_conn = self.get_neon_connection()
        neon_conn.autocommit = False

        try:
            with neon_conn.cursor() as neon_cur:
                col_defs = [
                    '"__hc_id" BIGSERIAL PRIMARY KEY',
                    '"__user_id" BIGINT NOT NULL',
                    '"__imported_at" TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP'
                ]
                for col in cols:
                    col_defs.append(f'"{col["clean_name"]}" {col["pg_type"]}')

                create_ddl = f'CREATE TABLE IF NOT EXISTS "{pg_table}" (\n  ' + ',\n  '.join(col_defs) + '\n);'
                neon_cur.execute(create_ddl)

                idx_name = f"idx_{pg_table[:45]}_uid"
                neon_cur.execute(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{pg_table}" ("__user_id");')

                # Clear old records for user
                neon_cur.execute(f'DELETE FROM "{pg_table}" WHERE "__user_id" = %s;', [self.user.id])

                # 3. Batch insert local rows into Neon
                if local_rows:
                    target_cols_clause = '"__user_id", ' + ', '.join([f'"{c}"' for c in clean_cols])
                    placeholders = '%s, ' + ', '.join(['%s'] * len(clean_cols))
                    insert_sql = f'INSERT INTO "{pg_table}" ({target_cols_clause}) VALUES ({placeholders})'

                    batch_params = []
                    for row in local_rows:
                        row_vals = [self.user.id]
                        for idx, col in enumerate(cols):
                            raw_val = row[idx] if idx < len(row) else None
                            coerced_val = self._coerce_value_for_pg(raw_val, col['pg_type'])
                            row_vals.append(coerced_val)
                        batch_params.append(row_vals)

                    psycopg2.extras.execute_batch(neon_cur, insert_sql, batch_params, page_size=200)

                neon_conn.commit()

            # 4. Update metadata in local database
            table_meta.is_synced_to_neon = True
            table_meta.neon_row_count = len(local_rows)
            table_meta.neon_synced_at = timezone.now()
            table_meta.save(update_fields=['is_synced_to_neon', 'neon_row_count', 'neon_synced_at'])

            return len(local_rows)

        except Exception as e:
            neon_conn.rollback()
            raise e
        finally:
            neon_conn.close()

    def sync_tables_batch(self, table_metas: List[IngestedTableMetadata], batch_log_holder: Optional[IngestionBatch] = None) -> Dict[str, Any]:
        """
        Syncs a list of tables to Neon with progress tracking.
        """
        total = len(table_metas)
        synced_count = 0
        total_rows_synced = 0
        failed_tables = []

        for idx, meta in enumerate(table_metas):
            try:
                if batch_log_holder:
                    batch_log_holder.progress_percent = int(((idx) / max(total, 1)) * 95) + 5
                    batch_log_holder.current_table = meta.source_table_name
                    batch_log_holder.tables_completed = synced_count
                    batch_log_holder.rows_migrated = total_rows_synced
                    batch_log_holder.status_message = f"Syncing to Neon: '{meta.display_title or meta.source_table_name}' ({idx + 1}/{total})..."
                    batch_log_holder.save(update_fields=['progress_percent', 'current_table', 'tables_completed', 'rows_migrated', 'status_message'])

                rows_synced = self.sync_table(meta)
                synced_count += 1
                total_rows_synced += rows_synced

            except Exception as e:
                failed_tables.append({'table': meta.source_table_name, 'error': str(e)})
                if batch_log_holder:
                    batch_log_holder.log += f"\n[ERROR] Sync failed for {meta.source_table_name}: {str(e)}"
                    batch_log_holder.save(update_fields=['log'])

        if batch_log_holder:
            batch_log_holder.progress_percent = 100
            batch_log_holder.tables_completed = synced_count
            batch_log_holder.rows_migrated = total_rows_synced
            batch_log_holder.status = IngestionBatch.STATUS_COMPLETED
            batch_log_holder.status_message = f"Neon Sync Complete: {synced_count}/{total} tables synced ({total_rows_synced} rows)."
            batch_log_holder.save()

        return {
            'total_requested': total,
            'synced_count': synced_count,
            'total_rows_synced': total_rows_synced,
            'failed_tables': failed_tables
        }
