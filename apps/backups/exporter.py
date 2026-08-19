import os
import csv
import gzip
import zipfile
import sqlite3
import datetime
from django.db import connection
from django.conf import settings
from apps.ingestion.models import IngestedTableMetadata

class HealthDataExporter:
    def __init__(self, user):
        self.user = user
        self.tables = IngestedTableMetadata.objects.filter(user=user)
        self.scratch_dir = os.path.join(settings.MEDIA_ROOT, 'backups', str(user.id))
        os.makedirs(self.scratch_dir, exist_ok=True)

    def _get_timestamp(self) -> str:
        return datetime.datetime.now().strftime('%Y%m%d_%H%M%S')

    def export_sqlite(self) -> str:
        """
        Reconstructs a clean SQLite database from the user's PostgreSQL tables.
        """
        file_name = f"healthconnect_export_{self.user.id}_{self._get_timestamp()}.sqlite"
        output_path = os.path.join(self.scratch_dir, file_name)

        if os.path.exists(output_path):
            os.remove(output_path)

        sqlite_conn = sqlite3.connect(output_path)
        sqlite_cur = sqlite_conn.cursor()

        for meta in self.tables:
            src_name = meta.source_table_name
            pg_table = meta.pg_table_name
            cols = meta.columns_schema

            # Build SQLite table DDL
            col_defs = []
            for col in cols:
                c_name = col['clean_name']
                c_type = col['source_type']
                col_defs.append(f'"{c_name}" {c_type}')

            create_sql = f'CREATE TABLE "{src_name}" (\n  ' + ',\n  '.join(col_defs) + '\n);'
            sqlite_cur.execute(create_sql)

            rows = []
            try:
                with connection.cursor() as pg_cursor:
                    pg_cursor.execute(f'SELECT {select_cols_clause} FROM "{pg_table}" WHERE "__user_id" = %s', [self.user.id])
                    rows = pg_cursor.fetchall()
            except Exception:
                rows = []

            if rows:
                placeholders = ', '.join(['?'] * len(cols))
                insert_sql = f'INSERT INTO "{src_name}" VALUES ({placeholders})'
                
                # Format rows for sqlite
                formatted_rows = []
                for r in rows:
                    row_vals = []
                    for v in r:
                        if isinstance(v, (datetime.datetime, datetime.date)):
                            row_vals.append(v.isoformat())
                        else:
                            row_vals.append(v)
                    formatted_rows.append(row_vals)

                sqlite_cur.executemany(insert_sql, formatted_rows)

        sqlite_conn.commit()
        sqlite_conn.close()

        return output_path

    def export_sql_gz(self) -> str:
        """
        Generates a compressed .sql.gz dump containing table definitions and INSERTs.
        """
        file_name = f"healthconnect_dump_{self.user.id}_{self._get_timestamp()}.sql.gz"
        output_path = os.path.join(self.scratch_dir, file_name)

        sql_statements = [
            f"-- HealthConnect Studio PostgreSQL Data Dump",
            f"-- User: {self.user.email}",
            f"-- Date: {datetime.datetime.now().isoformat()}",
            "\n"
        ]

        for meta in self.tables:
            pg_table = meta.pg_table_name
            cols = meta.columns_schema
            col_list = [f'"{c["clean_name"]}"' for c in cols]
            select_cols_clause = ', '.join(col_list)

            sql_statements.append(f"-- Table: {pg_table}")

            rows = []
            try:
                with connection.cursor() as pg_cursor:
                    pg_cursor.execute(f'SELECT {select_cols_clause} FROM "{pg_table}" WHERE "__user_id" = %s', [self.user.id])
                    rows = pg_cursor.fetchall()
            except Exception:
                rows = []

            for r in rows:
                vals_str = []
                for v in r:
                    if v is None:
                        vals_str.append('NULL')
                    elif isinstance(v, (int, float)):
                        vals_str.append(str(v))
                    else:
                        clean_v = str(v).replace("'", "''")
                        vals_str.append(f"'{clean_v}'")

                sql_statements.append(f'INSERT INTO "{pg_table}" ({select_cols_clause}) VALUES ({", ".join(vals_str)});')

            sql_statements.append("\n")

        full_sql = "\n".join(sql_statements)
        with gzip.open(output_path, 'wt', encoding='utf-8') as f:
            f.write(full_sql)

        return output_path

    def export_csv_zip(self) -> str:
        """
        Exports all user tables as CSV files bundled into a single ZIP archive.
        """
        file_name = f"healthconnect_csv_bundle_{self.user.id}_{self._get_timestamp()}.zip"
        output_path = os.path.join(self.scratch_dir, file_name)

        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for meta in self.tables:
                src_name = meta.source_table_name
                pg_table = meta.pg_table_name
                cols = [c['clean_name'] for c in meta.columns_schema]
                select_cols_clause = ', '.join([f'"{c}"' for c in cols])

                rows = []
                try:
                    with connection.cursor() as pg_cursor:
                        pg_cursor.execute(f'SELECT {select_cols_clause} FROM "{pg_table}" WHERE "__user_id" = %s', [self.user.id])
                        rows = pg_cursor.fetchall()
                except Exception:
                    rows = []

                # Generate CSV string
                temp_csv_path = os.path.join(self.scratch_dir, f"{src_name}.csv")
                with open(temp_csv_path, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(cols)
                    for r in rows:
                        writer.writerow(r)

                zip_file.write(temp_csv_path, arcname=f"{src_name}.csv")
                os.remove(temp_csv_path)

        return output_path
