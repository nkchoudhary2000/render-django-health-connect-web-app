import re
import json
import sqlite3
import datetime
from dateutil import parser as date_parser
from django.db import connection, transaction
from typing import Dict, List, Any, Tuple
from .models import IngestedTableMetadata, IngestionBatch

SQLITE_TO_PG_MAP = {
    'INTEGER': 'BIGINT',
    'INT': 'BIGINT',
    'BIGINT': 'BIGINT',
    'TINYINT': 'INTEGER',
    'SMALLINT': 'INTEGER',
    'REAL': 'DOUBLE PRECISION',
    'FLOAT': 'DOUBLE PRECISION',
    'DOUBLE': 'DOUBLE PRECISION',
    'DOUBLE PRECISION': 'DOUBLE PRECISION',
    'NUMERIC': 'NUMERIC',
    'DECIMAL': 'NUMERIC',
    'TEXT': 'TEXT',
    'VARCHAR': 'TEXT',
    'CHAR': 'TEXT',
    'CLOB': 'TEXT',
    'STRING': 'TEXT',
    'BLOB': 'BYTEA',
    'BINARY': 'BYTEA',
    'DATETIME': 'TIMESTAMPTZ',
    'TIMESTAMP': 'TIMESTAMPTZ',
    'DATE': 'DATE',
    'BOOLEAN': 'BOOLEAN',
    'BOOL': 'BOOLEAN',
    'JSON': 'JSONB',
}

def clean_identifier(name: str) -> str:
    """Cleans a table or column name into a safe SQL identifier."""
    cleaned = re.sub(r'[^a-zA-Z0-9_]', '_', name).lower().strip('_')
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"col_{cleaned}"
    return cleaned[:60]


class DynamicDatabaseMigrator:
    def __init__(self, user, batch: IngestionBatch = None):
        self.user = user
        self.batch = batch
        self.log_entries: List[str] = []

    def log(self, message: str):
        timestamp = datetime.datetime.now().strftime('%H:%M:%S')
        entry = f"[{timestamp}] {message}"
        self.log_entries.append(entry)
        if self.batch:
            try:
                self.batch.log = "\n".join(self.log_entries[-40:])
                self.batch.save(update_fields=['log'])
            except Exception:
                pass

    def map_column_type(self, raw_type: str) -> str:
        raw_upper = (raw_type or 'TEXT').upper().split('(')[0].strip()
        return SQLITE_TO_PG_MAP.get(raw_upper, 'TEXT')

    def build_pg_table_name(self, source_table_name: str) -> str:
        clean_name = clean_identifier(source_table_name)
        return f"hc_{self.user.id}_{clean_name}"

    def create_dynamic_table(self, pg_table_name: str, columns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Creates dynamic table in PostgreSQL (or current active Django database).
        """
        col_defs = [
            '"__hc_id" BIGSERIAL PRIMARY KEY' if connection.vendor == 'postgresql' else '"__hc_id" INTEGER PRIMARY KEY AUTOINCREMENT',
            '"__user_id" BIGINT NOT NULL',
            '"__imported_at" TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP' if connection.vendor == 'postgresql' else '"__imported_at" TIMESTAMP DEFAULT CURRENT_TIMESTAMP'
        ]

        mapped_columns = []
        pk_cols = []
        for col in columns:
            col_name = clean_identifier(col['name'])
            pg_type = self.map_column_type(col['type'])
            
            # Avoid collision with internal columns
            if col_name in ('__hc_id', '__user_id', '__imported_at'):
                col_name = f"orig_{col_name}"

            is_pk = col.get('pk', False) or col['name'].lower() in ('id', 'client_record_id', 'uuid')
            if is_pk:
                pk_cols.append(col_name)

            mapped_columns.append({
                'source_name': col['name'],
                'clean_name': col_name,
                'source_type': col['type'],
                'pg_type': pg_type,
                'pk': is_pk,
                'notnull': col.get('notnull', False)
            })

            col_defs.append(f'"{col_name}" {pg_type}')

        ddl = f'CREATE TABLE IF NOT EXISTS "{pg_table_name}" (\n  ' + ',\n  '.join(col_defs) + '\n);'
        
        with connection.cursor() as cursor:
            cursor.execute(ddl)

            # Create index on __user_id for fast queries
            idx_name = f"idx_{pg_table_name[:45]}_uid"
            cursor.execute(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{pg_table_name}" ("__user_id");')

            # Create unique index on primary key / record ID for deduplication
            if pk_cols:
                pk_col = pk_cols[0]
                uniq_idx = f"uniq_{pg_table_name[:40]}_{pk_col[:15]}"
                cursor.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS "{uniq_idx}" ON "{pg_table_name}" ("__user_id", "{pk_col}");')

        self.log(f"Dynamic table '{pg_table_name}' verified/created.")
        return mapped_columns

    def _coerce_value(self, val: Any, pg_type: str) -> Any:
        """
        Coerces loose SQLite values cleanly to strict PostgreSQL typed values.
        """
        if val is None:
            return None

        # Clean null byte in strings for PostgreSQL
        if isinstance(val, str):
            val = val.replace('\x00', '').strip()
            if val == '' and pg_type in ('BIGINT', 'INTEGER', 'DOUBLE PRECISION', 'NUMERIC', 'TIMESTAMPTZ', 'TIMESTAMP', 'DATE', 'BOOLEAN'):
                return None

        # 1. Timestamps / Dates
        if pg_type in ('TIMESTAMPTZ', 'TIMESTAMP', 'DATE'):
            if isinstance(val, (int, float)):
                try:
                    if val > 1e11: # Epoch Milliseconds
                        return datetime.datetime.fromtimestamp(val / 1000.0, tz=datetime.timezone.utc)
                    else: # Epoch Seconds
                        return datetime.datetime.fromtimestamp(val, tz=datetime.timezone.utc)
                except Exception:
                    return None
            elif isinstance(val, str):
                val_str = val.strip()
                # Check if it's numeric epoch in string
                if val_str.isdigit():
                    try:
                        num_epoch = int(val_str)
                        if num_epoch > 1e11:
                            return datetime.datetime.fromtimestamp(num_epoch / 1000.0, tz=datetime.timezone.utc)
                        else:
                            return datetime.datetime.fromtimestamp(num_epoch, tz=datetime.timezone.utc)
                    except Exception:
                        pass
                try:
                    return date_parser.parse(val_str)
                except Exception:
                    return None

        # 2. Integers
        elif pg_type in ('BIGINT', 'INTEGER'):
            try:
                if isinstance(val, (int, float)):
                    return int(val)
                elif isinstance(val, str):
                    clean_str = val.split('.')[0].strip()
                    return int(clean_str)
            except Exception:
                return None

        # 3. Floats / Numbers
        elif pg_type in ('DOUBLE PRECISION', 'NUMERIC'):
            try:
                return float(val)
            except Exception:
                return None

        # 4. Booleans
        elif pg_type == 'BOOLEAN':
            if isinstance(val, bool):
                return val
            if isinstance(val, (int, float)):
                return bool(val)
            if isinstance(val, str):
                return val.lower() in ('1', 'true', 't', 'yes', 'y')

        # 5. Binary Blobs
        elif pg_type == 'BYTEA':
            if isinstance(val, (bytes, bytearray)):
                return bytes(val)
            if isinstance(val, str):
                return val.encode('utf-8')

        # 6. JSONB
        elif pg_type == 'JSONB':
            if isinstance(val, (dict, list)):
                return json.dumps(val)
            if isinstance(val, str):
                try:
                    json.loads(val)
                    return val
                except Exception:
                    return json.dumps(val)

        # 7. Text
        elif isinstance(val, (dict, list)):
            return json.dumps(val)

        return str(val) if val is not None else None

    def migrate_table_data(self, sqlite_path: str, source_table: str, pg_table_name: str, mapped_columns: List[Dict[str, Any]]) -> int:
        """
        Reads rows from SQLite in chunks and bulk-inserts into PostgreSQL table with deduplication.
        """
        src_conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
        src_conn.row_factory = sqlite3.Row
        src_cursor = src_conn.cursor()

        col_names = [f'"{c["clean_name"]}"' for c in mapped_columns]
        target_cols_clause = '"__user_id", ' + ', '.join(col_names)
        
        # Django connection cursor always uses %s parameter placeholders
        placeholders = '%s, ' + ', '.join(['%s'] * len(mapped_columns))
        
        pk_cols = [c['clean_name'] for c in mapped_columns if c.get('pk')]
        if connection.vendor == 'postgresql':
            if pk_cols:
                conflict_clause = f'ON CONFLICT ("__user_id", "{pk_cols[0]}") DO NOTHING'
            else:
                conflict_clause = 'ON CONFLICT DO NOTHING'
            insert_sql = f'INSERT INTO "{pg_table_name}" ({target_cols_clause}) VALUES ({placeholders}) {conflict_clause}'
        else:
            # SQLite supports INSERT OR IGNORE for deduplication
            insert_sql = f'INSERT OR IGNORE INTO "{pg_table_name}" ({target_cols_clause}) VALUES ({placeholders})'

        chunk_size = 250

        try:
            src_cursor.execute(f'SELECT * FROM "{source_table}"')

            while True:
                rows = src_cursor.fetchmany(chunk_size)
                if not rows:
                    break

                batch_params = []
                for row in rows:
                    row_vals = [self.user.id]
                    for col in mapped_columns:
                        src_name = col['source_name']
                        raw_val = row[src_name] if src_name in row.keys() else None
                        coerced_val = self._coerce_value(raw_val, col['pg_type'])
                        row_vals.append(coerced_val)
                    batch_params.append(row_vals)

                # Attempt bulk insert
                try:
                    with connection.cursor() as dest_cursor:
                        dest_cursor.executemany(insert_sql, batch_params)
                except Exception as bulk_err:
                    # Fallback to row-by-row insert to avoid losing valid rows
                    for single_row_vals in batch_params:
                        try:
                            with connection.cursor() as single_cursor:
                                single_cursor.execute(insert_sql, single_row_vals)
                        except Exception:
                            pass

            # Query total current records in table for accurate total count
            with connection.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{pg_table_name}" WHERE "__user_id" = %s', [self.user.id])
                total_current_rows = cur.fetchone()[0]

            self.log(f"Table '{pg_table_name}' synchronized. Total records: {total_current_rows}.")
            return total_current_rows

        finally:
            src_conn.close()

    def run_full_migration(self, sqlite_path: str, inspection_data: Dict[str, Any]) -> List[IngestedTableMetadata]:
        """
        Executes end-to-end migration of all tables in inspection data with real-time progress updates.
        """
        from .analyzer import HealthSchemaAnalyzer

        self.log(f"Starting ingestion for user: {self.user.email}")
        created_metas = []
        analyzer = HealthSchemaAnalyzer()
        tables = inspection_data.get('tables', [])
        total_tables = len(tables)
        total_rows_migrated = 0

        if self.batch:
            self.batch.table_count = total_tables
            self.batch.row_count = inspection_data.get('total_rows', 0)
            self.batch.status = IngestionBatch.STATUS_PROCESSING
            self.batch.progress_percent = 5
            self.batch.status_message = "Preparing dynamic PostgreSQL schemas..."
            self.batch.save(update_fields=['table_count', 'row_count', 'status', 'progress_percent', 'status_message'])

        for idx, tbl in enumerate(tables):
            src_name = tbl['table_name']
            pg_name = self.build_pg_table_name(src_name)
            
            if self.batch:
                pct = int((idx / max(total_tables, 1)) * 90) + 5
                self.batch.current_table = src_name
                self.batch.progress_percent = pct
                self.batch.tables_completed = idx
                self.batch.rows_migrated = total_rows_migrated
                self.batch.status_message = f"Syncing table '{src_name}' ({idx + 1}/{total_tables})..."
                self.batch.save(update_fields=['current_table', 'progress_percent', 'tables_completed', 'rows_migrated', 'status_message'])

            self.log(f"Processing table [{idx + 1}/{total_tables}]: {src_name} -> {pg_name}")
            mapped_cols = self.create_dynamic_table(pg_name, tbl['columns'])
            inserted_rows = self.migrate_table_data(sqlite_path, src_name, pg_name, mapped_cols)
            total_rows_migrated += inserted_rows

            # Analyze health semantics
            analysis = analyzer.analyze_table(src_name, mapped_cols, tbl.get('samples', []))

            # Store / update IngestedTableMetadata
            meta, created = IngestedTableMetadata.objects.update_or_create(
                user=self.user,
                source_table_name=src_name,
                defaults={
                    'batch': self.batch,
                    'pg_table_name': pg_name,
                    'display_title': analysis['display_title'],
                    'row_count': inserted_rows,
                    'columns_schema': mapped_cols,
                    'detected_category': analysis['category'],
                    'recommended_chart': analysis['recommended_chart'],
                    'time_column': analysis.get('time_column'),
                    'value_column': analysis.get('value_column'),
                    'secondary_value_column': analysis.get('secondary_value_column'),
                    'stats_cache': analysis.get('stats_summary', {}),
                    'is_active': True,
                }
            )
            created_metas.append(meta)

        if self.batch:
            self.batch.progress_percent = 100
            self.batch.tables_completed = total_tables
            self.batch.rows_migrated = total_rows_migrated
            self.batch.status = IngestionBatch.STATUS_COMPLETED
            self.batch.status_message = f"Successfully synced all {total_tables} tables into Neon PostgreSQL."
            self.batch.save(update_fields=['progress_percent', 'tables_completed', 'rows_migrated', 'status', 'status_message'])

        self.log("All tables successfully migrated and metadata indexed.")
        return created_metas
