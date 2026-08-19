import json
import os
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from apps.ingestion.models import IngestedTableMetadata
from apps.dashboard.models import DashboardWidget
from apps.backups.exporter import HealthDataExporter

User = get_user_model()

class DashboardAndExporterTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='grid_tester',
            email='grid@example.com',
            password='TestPassword123!'
        )
        self.client.force_login(self.user)

        self.table_meta = IngestedTableMetadata.objects.create(
            user=self.user,
            source_table_name='heart_rate_record',
            pg_table_name=f'hc_{self.user.id}_heart_rate_record',
            display_title='Heart Rate & Pulse',
            row_count=100,
            columns_schema=[
                {'clean_name': 'bpm', 'pg_type': 'DOUBLE PRECISION', 'source_name': 'bpm', 'source_type': 'REAL'},
                {'clean_name': 'start_time', 'pg_type': 'TIMESTAMPTZ', 'source_name': 'start_time', 'source_type': 'TEXT'}
            ],
            detected_category='HEART_RATE',
            recommended_chart='spline_area',
            time_column='start_time',
            value_column='bpm'
        )

        self.widget = DashboardWidget.objects.create(
            user=self.user,
            table_metadata=self.table_meta,
            title='Heart Rate',
            chart_type='spline_area',
            x=0, y=0, w=6, h=4
        )

    def test_save_grid_layout_api(self):
        payload = {
            'items': [
                {
                    'id': self.widget.id,
                    'x': 2,
                    'y': 4,
                    'w': 8,
                    'h': 5,
                    'chart_type': 'bar_chart',
                    'visible': True
                }
            ]
        }

        response = self.client.post(
            '/dashboard/api/save-layout/',
            data=json.dumps(payload),
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 200)
        self.widget.refresh_from_db()
        self.assertEqual(self.widget.x, 2)
        self.assertEqual(self.widget.y, 4)
        self.assertEqual(self.widget.w, 8)
        self.assertEqual(self.widget.h, 5)
        self.assertEqual(self.widget.chart_type, 'bar_chart')

    def test_data_exporter_multi_format(self):
        exporter = HealthDataExporter(self.user)
        
        # Test SQLite export
        sqlite_file = exporter.export_sqlite()
        self.assertTrue(os.path.exists(sqlite_file))
        self.assertTrue(sqlite_file.endswith('.sqlite'))
        if os.path.exists(sqlite_file):
            os.remove(sqlite_file)

        # Test SQL.gz export
        sql_file = exporter.export_sql_gz()
        self.assertTrue(os.path.exists(sql_file))
        self.assertTrue(sql_file.endswith('.sql.gz'))
        if os.path.exists(sql_file):
            os.remove(sql_file)

        # Test CSV.zip export
        csv_file = exporter.export_csv_zip()
        self.assertTrue(os.path.exists(csv_file))
        self.assertTrue(csv_file.endswith('.zip'))
        if os.path.exists(csv_file):
            os.remove(csv_file)

    def test_inline_update_cell_api(self):
        # Create dynamic table for testing
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute(f'''
                CREATE TABLE "{self.table_meta.pg_table_name}" (
                    "__hc_id" INTEGER PRIMARY KEY AUTOINCREMENT,
                    "__user_id" BIGINT,
                    "bpm" DOUBLE PRECISION,
                    "start_time" TEXT
                );
            ''')
            cursor.execute(f'''
                INSERT INTO "{self.table_meta.pg_table_name}" ("__user_id", "bpm", "start_time")
                VALUES (%s, %s, %s);
            ''', [self.user.id, 72.5, '2026-08-19T00:00:00Z'])

        response = self.client.post(
            f'/dashboard/api/table/{self.table_meta.id}/update-cell/',
            data={
                'row_id': 1,
                'column_name': 'bpm',
                'new_value': '88.0'
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('88', response.content.decode())

    def test_clear_dashboard_and_customize_metrics(self):
        # 1. Test Clear Dashboard
        response = self.client.post('/dashboard/api/clear/')
        self.assertEqual(response.status_code, 302)
        self.widget.refresh_from_db()
        self.assertFalse(self.widget.visible)

        # 2. Test Customize Metrics
        response = self.client.post(
            '/dashboard/api/customize-metrics/',
            data={'table_ids': [self.table_meta.id]}
        )
        self.assertEqual(response.status_code, 302)
        self.widget.refresh_from_db()
        self.assertTrue(self.widget.visible)

    def test_widget_data_graceful_on_missing_table(self):
        # Table not created in DB, but widget exists; API should return 200 with deleted: True instead of 500 error
        response = self.client.get(f'/dashboard/api/widget/{self.widget.id}/data/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.get('deleted'))

    def test_widget_config_modal_and_update_api(self):
        # 1. Test Config Modal Partial
        response = self.client.get(f'/dashboard/api/widget/{self.widget.id}/config-modal/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Panel Graph & Aggregation Customizer')
        self.assertContains(response, 'Y-Axis Metric Column')

        # 2. Test Update Widget Config API
        response = self.client.post(
            f'/dashboard/api/widget/{self.widget.id}/config/',
            data={
                'title': 'My Customized Heart Rate',
                'chart_type': 'line',
                'time_column': 'start_time',
                'value_column': 'bpm',
                'record_limit': '50',
                'sort_order': 'DESC'
            }
        )
        self.assertEqual(response.status_code, 200)
        self.widget.refresh_from_db()
        self.assertEqual(self.widget.title, 'My Customized Heart Rate')
        self.assertEqual(self.widget.chart_type, 'line')
        self.assertEqual(self.widget.custom_config.get('value_column'), 'bpm')
        self.assertEqual(self.widget.custom_config.get('record_limit'), 50)
        self.assertEqual(self.widget.custom_config.get('sort_order'), 'DESC')

    def test_update_top_kpis_and_table_columns_api(self):
        # 1. Test Table Columns API
        response = self.client.get(f'/dashboard/api/table/{self.table_meta.id}/columns/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('columns', data)
        self.assertTrue(any(c['name'] == 'bpm' for c in data['columns']))

        # 2. Test Update Top KPIs API
        response = self.client.post(
            '/dashboard/api/top-kpis/',
            data={
                'kpi_1_table_id': self.table_meta.id,
                'kpi_1_column_name': 'bpm',
                'kpi_1_aggregation': 'max',
                'kpi_1_title': 'Peak Heart Rate',
                'kpi_1_unit': 'bpm',
                'kpi_1_color': 'rose',
                'kpi_1_icon': 'heart',
            }
        )
        self.assertEqual(response.status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(len(self.user.top_kpis_config), 1)
        self.assertEqual(self.user.top_kpis_config[0]['title'], 'Peak Heart Rate')
        self.assertEqual(self.user.top_kpis_config[0]['aggregation'], 'max')

    def test_data_explorer_table_rows_filtering_and_pagination(self):
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS "{self.table_meta.pg_table_name}" (
                    "__hc_id" INTEGER PRIMARY KEY AUTOINCREMENT,
                    "__user_id" BIGINT,
                    "bpm" DOUBLE PRECISION,
                    "start_time" TEXT
                );
            ''')
            cursor.execute(f'''
                INSERT INTO "{self.table_meta.pg_table_name}" ("__user_id", "bpm", "start_time")
                VALUES (%s, %s, %s), (%s, %s, %s), (%s, %s, %s);
            ''', [
                self.user.id, 65.0, '2026-08-19 08:00:00',
                self.user.id, 120.0, '2026-08-19 12:00:00',
                self.user.id, 80.0, '2026-08-19 18:00:00'
            ])

        # 1. Test standard fetch with sorting DESC
        response = self.client.get(f'/dashboard/api/table/{self.table_meta.id}/rows/?sort_col=bpm&sort_dir=DESC')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '120')
        self.assertContains(response, 'Filter by Column')

        # 2. Test specific column filtering
        response = self.client.get(f'/dashboard/api/table/{self.table_meta.id}/rows/?filter_col=bpm&filter_val=120')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '120')
        self.assertNotContains(response, '65.0')

        # 3. Test global query search
        response = self.client.get(f'/dashboard/api/table/{self.table_meta.id}/rows/?q=08:00')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '65')
        self.assertNotContains(response, '120.0')

    def test_toggle_table_favorite_and_data_explorer_categories(self):
        # Initial state: not favorite
        self.assertFalse(self.table_meta.is_favorite)

        # 1. Toggle favorite ON
        response = self.client.post(f'/dashboard/api/table/{self.table_meta.id}/toggle-favorite/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['is_favorite'])
        self.table_meta.refresh_from_db()
        self.assertTrue(self.table_meta.is_favorite)

        # 2. Verify table is in Favorite category in Data Explorer view
        explorer_res = self.client.get('/dashboard/explorer/')
        self.assertEqual(explorer_res.status_code, 200)
        self.assertContains(explorer_res, 'Favorite Tables')
        self.assertContains(explorer_res, 'Heart Rate &amp; Pulse')

        # 3. Toggle favorite OFF
        response2 = self.client.post(f'/dashboard/api/table/{self.table_meta.id}/toggle-favorite/')
        self.assertEqual(response2.status_code, 200)
        data2 = response2.json()
        self.assertFalse(data2['is_favorite'])
        self.table_meta.refresh_from_db()
        self.assertFalse(self.table_meta.is_favorite)

    def test_format_cell_display_filter(self):
        from apps.dashboard.templatetags.dashboard_tags import format_cell_display

        # 1. Millisecond epoch (e.g. 1724072400000 -> 2024-08-19 13:00:00 UTC)
        ms_epoch = 1724072400000
        rendered_ms = format_cell_display(ms_epoch, 'start_time')
        self.assertTrue('2024-08-19' in rendered_ms)

        # 2. Second epoch (e.g. 1724072400)
        sec_epoch = 1724072400
        rendered_sec = format_cell_display(sec_epoch, 'end_time')
        self.assertTrue('2024-08-19' in rendered_sec)

        # 3. ISO string
        iso_str = '2024-08-19T14:30:00Z'
        rendered_iso = format_cell_display(iso_str, 'time')
        self.assertTrue('2024-08-19 14:30:00' in rendered_iso)

        # 4. Non-time column preserved
        self.assertEqual(format_cell_display(88.5, 'bpm'), '88.5')
        self.assertEqual(format_cell_display('Running', 'exercise_type'), 'Running')

    def test_sleep_duration_and_multi_interval_aggregation_engine(self):
        from apps.ingestion.models import IngestedTableMetadata
        from apps.dashboard.models import DashboardWidget
        from django.db import connection

        sleep_table = IngestedTableMetadata.objects.create(
            user=self.user,
            source_table_name='SleepSessionRecordTable',
            pg_table_name='hc_test_sleep_sessions',
            display_title='Sleep Sessions',
            row_count=2,
            detected_category='SLEEP',
            recommended_chart='bar_chart',
            columns_schema=[
                {'clean_name': 'start_time', 'pg_type': 'TEXT'},
                {'clean_name': 'end_time', 'pg_type': 'TEXT'},
                {'clean_name': 'notes', 'pg_type': 'TEXT'},
            ]
        )

        with connection.cursor() as cursor:
            cursor.execute(f'''
                CREATE TABLE IF NOT EXISTS "{sleep_table.pg_table_name}" (
                    "__hc_id" INTEGER PRIMARY KEY AUTOINCREMENT,
                    "__user_id" BIGINT,
                    "start_time" TEXT,
                    "end_time" TEXT,
                    "notes" TEXT
                );
            ''')
            # Insert 2 sleep sessions on 2024-08-19 (6.5 hrs night sleep + 1.5 hrs afternoon nap)
            cursor.execute(f'''
                INSERT INTO "{sleep_table.pg_table_name}" ("__user_id", "start_time", "end_time", "notes")
                VALUES 
                    (%s, '2024-08-19T00:00:00Z', '2024-08-19T06:30:00Z', 'Night Sleep'),
                    (%s, '2024-08-19T13:00:00Z', '2024-08-19T14:30:00Z', 'Afternoon Nap');
            ''', [self.user.id, self.user.id])

        widget = DashboardWidget.objects.create(
            user=self.user,
            table_metadata=sleep_table,
            title='Daily Sleep Total',
            chart_type='bar_chart',
            custom_config={
                'time_column': 'start_time',
                'end_time_column': 'end_time',
                'time_interval': 'daily',
                'aggregation': 'duration_hours',
                'date_preset': 'all'
            }
        )

        # Fetch widget data API
        response = self.client.get(f'/dashboard/api/widget/{widget.id}/data/')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        
        # 6.5 hrs + 1.5 hrs = 8.0 hrs on that date!
        self.assertEqual(data['series'][0]['data'], [8.0])
        self.assertEqual(data['kpi']['sum'], 8.0)
        self.assertEqual(data['kpi']['unit'], 'hrs')
