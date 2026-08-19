import os
from django.test import TestCase
from django.contrib.auth import get_user_model
from apps.ingestion.inspector import SQLiteInspector
from apps.ingestion.migrator import DynamicDatabaseMigrator
from apps.ingestion.analyzer import HealthSchemaAnalyzer
from apps.ingestion.sample_generator import generate_sample_health_db
from apps.ingestion.models import IngestedTableMetadata, IngestionBatch

User = get_user_model()

class IngestionAndMigrationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='health_tester',
            email='tester@healthconnect.io',
            password='TestPassword123!'
        )

    def test_sample_generation_and_inspection(self):
        """
        Verify that Health Connect sample DB is generated and inspected cleanly.
        """
        db_path = generate_sample_health_db()
        self.assertTrue(os.path.exists(db_path))

        inspector = SQLiteInspector(db_path)
        data = inspector.inspect()

        self.assertGreaterEqual(data['table_count'], 5)
        self.assertGreater(data['total_rows'], 0)

        # Check table names
        table_names = [t['table_name'] for t in data['tables']]
        self.assertIn('heart_rate_record', table_names)
        self.assertIn('steps_record', table_names)
        self.assertIn('blood_pressure_record', table_names)

        # Run migration into database
        migrator = DynamicDatabaseMigrator(user=self.user)
        metas = migrator.run_full_migration(db_path, data)

        self.assertEqual(len(metas), data['table_count'])

        # Verify metadata
        hr_meta = IngestedTableMetadata.objects.get(user=self.user, source_table_name='heart_rate_record')
        self.assertEqual(hr_meta.detected_category, 'HEART_RATE')
        self.assertEqual(hr_meta.recommended_chart, 'spline_area')

        steps_meta = IngestedTableMetadata.objects.get(user=self.user, source_table_name='steps_record')
        self.assertEqual(steps_meta.detected_category, 'STEPS')

        # Cleanup
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except Exception:
                pass

    def test_migration_progress_api(self):
        """
        Verify that migration progress endpoint returns percentage and completes.
        """
        from apps.ingestion.models import IngestionBatch
        from django.test import Client

        client = Client()
        client.force_login(self.user)

        batch = IngestionBatch.objects.create(
            user=self.user,
            filename='test_health.db',
            file_size=1024,
            status=IngestionBatch.STATUS_PROCESSING,
            progress_percent=45,
            status_message="Copying rows for 'heart_rate_record'...",
            tables_completed=2,
            table_count=5,
            rows_migrated=120
        )

        response = client.get(f'/ingestion/api/progress/{batch.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '45%')
        self.assertContains(response, '2 / 5 tables')
        self.assertContains(response, '120 rows')

        # Test completed state
        batch.status = IngestionBatch.STATUS_COMPLETED
        batch.progress_percent = 100
        batch.save()

        response_completed = client.get(f'/ingestion/api/progress/{batch.id}/')
        self.assertEqual(response_completed.status_code, 200)
        self.assertContains(response_completed, 'Local Studio Ingestion Complete!')

    def test_neon_sync_hub_view(self):
        """
        Verify that Neon Sync Hub renders table checklist and sync options.
        """
        from django.test import Client
        client = Client()
        client.force_login(self.user)

        IngestedTableMetadata.objects.create(
            user=self.user,
            source_table_name='speed_record',
            pg_table_name='hc_1_speed_record',
            display_title='Speed & Pace',
            row_count=250,
            columns_schema=[{'name': 'speed', 'clean_name': 'speed', 'type': 'REAL', 'pg_type': 'DOUBLE PRECISION'}]
        )

        response = client.get('/ingestion/sync-hub/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Neon PostgreSQL Sync Hub')
        self.assertContains(response, 'Speed')
        self.assertContains(response, 'Bulk Sync All')

    def test_reimport_deduplication(self):
        """
        Verify that re-importing the same database skips duplicates and maintains consistent row counts.
        """
        from apps.ingestion.sample_generator import generate_sample_health_db
        from apps.ingestion.inspector import SQLiteInspector
        from apps.ingestion.migrator import DynamicDatabaseMigrator

        db_path = generate_sample_health_db()
        try:
            insp = SQLiteInspector(db_path).inspect()
            mig = DynamicDatabaseMigrator(user=self.user)
            
            # Initial Migration
            metas1 = mig.run_full_migration(db_path, insp)
            total_rows_1 = sum(m.row_count for m in metas1)
            self.assertGreater(total_rows_1, 0)

            # Second Migration (Re-import)
            metas2 = mig.run_full_migration(db_path, insp)
            total_rows_2 = sum(m.row_count for m in metas2)
            
            # Row count should be identical due to deduplication, not doubled
            self.assertEqual(total_rows_1, total_rows_2)
        finally:
            if os.path.exists(db_path):
                os.remove(db_path)

    def test_admin_wipe_database_api(self):
        """
        Verify that admin wipe database endpoint drops dynamic tables and clears metadata.
        """
        from django.test import Client
        admin_client = Client()
        admin_client.force_login(self.user)

        response = admin_client.post('/admin-console/wipe-database/')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(IngestedTableMetadata.objects.count(), 0)
        self.assertEqual(IngestionBatch.objects.count(), 0)
        # Admin user should still exist
        self.assertTrue(User.objects.filter(id=self.user.id).exists())
