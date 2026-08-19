import sqlite3
import os
from typing import Dict, List, Any

class SQLiteInspector:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def inspect(self) -> Dict[str, Any]:
        """
        Inspects SQLite database file and returns table schemas, column types,
        indexes, foreign keys, row counts, and sample records.
        """
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"Database file not found: {self.db_path}")

        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        tables_data = []
        total_rows = 0

        try:
            # Fetch all user tables (ignore sqlite internal tables)
            cursor.execute("""
                SELECT name FROM sqlite_master 
                WHERE type IN ('table', 'view') 
                  AND name NOT LIKE 'sqlite_%' 
                  AND name NOT LIKE 'android_metadata'
                ORDER BY name;
            """)
            table_names = [row['name'] for row in cursor.fetchall()]

            for tbl in table_names:
                # Column information: cid, name, type, notnull, dflt_value, pk
                cursor.execute(f'PRAGMA table_info("{tbl}");')
                raw_cols = cursor.fetchall()
                columns = []
                for col in raw_cols:
                    columns.append({
                        'cid': col['cid'],
                        'name': col['name'],
                        'type': (col['type'] or 'TEXT').upper(),
                        'notnull': bool(col['notnull']),
                        'default_value': col['dflt_value'],
                        'pk': bool(col['pk']),
                    })

                # Row count
                try:
                    cursor.execute(f'SELECT COUNT(*) as count FROM "{tbl}";')
                    row_count = cursor.fetchone()['count']
                except Exception:
                    row_count = 0

                total_rows += row_count

                # Sample records
                samples = []
                try:
                    cursor.execute(f'SELECT * FROM "{tbl}" LIMIT 5;')
                    for r in cursor.fetchall():
                        sample_dict = {}
                        for k in r.keys():
                            val = r[k]
                            if isinstance(val, bytes):
                                sample_dict[k] = f"<binary blob: {len(val)} bytes>"
                            else:
                                sample_dict[k] = val
                        samples.append(sample_dict)
                except Exception:
                    pass

                # Foreign keys
                fks = []
                try:
                    cursor.execute(f'PRAGMA foreign_key_list("{tbl}");')
                    for fk in cursor.fetchall():
                        fks.append({
                            'id': fk['id'],
                            'seq': fk['seq'],
                            'table': fk['table'],
                            'from': fk['from'],
                            'to': fk['to'],
                        })
                except Exception:
                    pass

                # Indexes
                indexes = []
                try:
                    cursor.execute(f'PRAGMA index_list("{tbl}");')
                    for idx in cursor.fetchall():
                        indexes.append({
                            'name': idx['name'],
                            'unique': bool(idx['unique']),
                        })
                except Exception:
                    pass

                tables_data.append({
                    'table_name': tbl,
                    'row_count': row_count,
                    'columns': columns,
                    'samples': samples,
                    'foreign_keys': fks,
                    'indexes': indexes,
                })

            return {
                'table_count': len(tables_data),
                'total_rows': total_rows,
                'tables': tables_data,
            }

        finally:
            conn.close()
