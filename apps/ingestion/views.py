import os
import time
from typing import List
import shutil
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.conf import settings

from .models import IngestionBatch, IngestedTableMetadata
from .inspector import SQLiteInspector
from .migrator import DynamicDatabaseMigrator
from .sample_generator import generate_sample_health_db
from apps.dashboard.models import DashboardWidget

@login_required
def upload_view(request):
    """
    Main page for file upload dropzone, schema inspection, and ingestion history.
    """
    batches = IngestionBatch.objects.filter(user=request.user)
    tables = IngestedTableMetadata.objects.filter(user=request.user)

    context = {
        'batches': batches,
        'tables': tables,
        'total_tables': tables.count(),
        'total_rows': sum(t.row_count for t in tables),
    }
    return render(request, 'ingestion/upload.html', context)


@login_required
@require_POST
def upload_and_inspect_api(request):
    """
    Handles file upload, saves temporarily, runs SQLite inspection,
    and returns preview HTML for HTMX or JSON.
    """
    if 'db_file' not in request.FILES:
        return HttpResponse('<div class="p-4 bg-rose-500/20 text-rose-300 rounded-xl">No file uploaded. Please select a .db file.</div>', status=400)

    uploaded_file = request.FILES['db_file']
    filename = uploaded_file.name

    if not (filename.endswith('.db') or filename.endswith('.sqlite') or filename.endswith('.sqlite3')):
        return HttpResponse('<div class="p-4 bg-rose-500/20 text-rose-300 rounded-xl">Invalid file format. Please upload a SQLite (*.db, *.sqlite, *.sqlite3) file.</div>', status=400)

    # Save to user temp upload directory
    upload_dir = os.path.join(settings.MEDIA_ROOT, 'temp_uploads', str(request.user.id))
    os.makedirs(upload_dir, exist_ok=True)
    temp_path = os.path.join(upload_dir, f"{int(time.time())}_{filename}")

    with open(temp_path, 'wb+') as destination:
        for chunk in uploaded_file.chunks():
            destination.write(chunk)

    try:
        inspector = SQLiteInspector(temp_path)
        inspection = inspector.inspect()

        # Render preview partial
        return render(request, 'ingestion/partials/schema_preview.html', {
            'filename': filename,
            'temp_path': temp_path,
            'file_size': uploaded_file.size,
            'inspection': inspection,
        })
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return HttpResponse(f'<div class="p-4 bg-rose-500/20 text-rose-300 rounded-xl">Failed to inspect SQLite database: {str(e)}</div>', status=400)


def _run_migration_worker(batch_id: int, temp_path: str, user_id: int):
    """
    Background worker thread to execute dynamic migration and update batch progress.
    """
    from django.db import connection
    from django.contrib.auth import get_user_model
    UserModel = get_user_model()

    # Close old thread connection to prevent connection sharing issues
    connection.close()

    try:
        user = UserModel.objects.get(id=user_id)
        batch = IngestionBatch.objects.get(id=batch_id)
        start_time = time.time()

        inspector = SQLiteInspector(temp_path)
        inspection = inspector.inspect()

        migrator = DynamicDatabaseMigrator(user=user, batch=batch)
        created_metas = migrator.run_full_migration(temp_path, inspection)

        duration = round(time.time() - start_time, 2)
        total_rows = sum(m.row_count for m in created_metas)

        batch.status = IngestionBatch.STATUS_COMPLETED
        batch.table_count = len(created_metas)
        batch.row_count = total_rows
        batch.duration_seconds = duration
        batch.progress_percent = 100
        batch.status_message = f"Migration finished! Synced {len(created_metas)} tables and {total_rows} records."
        batch.save()

        # Automatically create or update Dashboard Widgets
        for idx, meta in enumerate(created_metas):
            x_pos = (idx % 2) * 6
            y_pos = (idx // 2) * 4

            DashboardWidget.objects.get_or_create(
                user=user,
                table_metadata=meta,
                defaults={
                    'title': meta.display_title or meta.source_table_name,
                    'chart_type': meta.recommended_chart,
                    'x': x_pos,
                    'y': y_pos,
                    'w': 6,
                    'h': 4,
                    'visible': True,
                    'order': idx,
                }
            )

        # Cleanup temp file
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass

    except Exception as e:
        try:
            connection.close()
            batch = IngestionBatch.objects.get(id=batch_id)
            batch.status = IngestionBatch.STATUS_FAILED
            batch.status_message = f"Error: {str(e)}"
            batch.log += f"\n[ERROR] Migration failed: {str(e)}"
            batch.save()
        except Exception:
            pass


@login_required
@require_POST
def execute_migration_api(request):
    """
    Spawns background migration worker and returns real-time progress tracker.
    """
    import threading

    temp_path = request.POST.get('temp_path')
    filename = request.POST.get('filename', 'health_connect.db')

    if not temp_path or not os.path.exists(temp_path):
        return HttpResponse('<div class="p-4 bg-rose-500/20 text-rose-300 rounded-xl">Uploaded database file expired. Please upload again.</div>', status=400)

    file_size = os.path.getsize(temp_path)

    batch = IngestionBatch.objects.create(
        user=request.user,
        filename=filename,
        file_size=file_size,
        status=IngestionBatch.STATUS_PROCESSING,
        progress_percent=5,
        status_message="Connecting to Neon PostgreSQL & preparing dynamic DDL..."
    )

    # Launch threaded migration
    worker_thread = threading.Thread(
        target=_run_migration_worker,
        args=(batch.id, temp_path, request.user.id)
    )
    worker_thread.daemon = True
    worker_thread.start()

    return render(request, 'ingestion/partials/migration_progress.html', {'batch': batch})


@login_required
def migration_progress_api(request, batch_id):
    """
    HTMX polling endpoint returning live progress bar, percentages, and logs.
    """
    batch = get_object_or_404(IngestionBatch, id=batch_id, user=request.user)

    if batch.status == IngestionBatch.STATUS_COMPLETED:
        tables = IngestedTableMetadata.objects.filter(user=request.user, batch=batch)
        return render(request, 'ingestion/partials/migration_success.html', {
            'batch': batch,
            'tables': tables,
            'total_rows': batch.row_count,
            'duration': batch.duration_seconds,
        })
    elif batch.status == IngestionBatch.STATUS_FAILED:
        return render(request, 'ingestion/partials/migration_failed.html', {'batch': batch})
    else:
        return render(request, 'ingestion/partials/migration_progress.html', {'batch': batch})


@login_required
@require_POST
def generate_sample_api(request):
    """
    Generates a realistic sample Health Connect database and ingests it automatically.
    """
    try:
        sample_path = generate_sample_health_db()
        filename = os.path.basename(sample_path)
        file_size = os.path.getsize(sample_path)

        start_time = time.time()
        batch = IngestionBatch.objects.create(
            user=request.user,
            filename=f"Sample: {filename}",
            file_size=file_size,
            status=IngestionBatch.STATUS_PROCESSING
        )

        inspector = SQLiteInspector(sample_path)
        inspection = inspector.inspect()

        migrator = DynamicDatabaseMigrator(user=request.user, batch=batch)
        created_metas = migrator.run_full_migration(sample_path, inspection)

        duration = round(time.time() - start_time, 2)
        total_rows = sum(m.row_count for m in created_metas)

        batch.status = IngestionBatch.STATUS_COMPLETED
        batch.table_count = len(created_metas)
        batch.row_count = total_rows
        batch.duration_seconds = duration
        batch.save()

        # Generate default dashboard widgets
        for idx, meta in enumerate(created_metas):
            x_pos = (idx % 2) * 6
            y_pos = (idx // 2) * 4

            DashboardWidget.objects.get_or_create(
                user=request.user,
                table_metadata=meta,
                defaults={
                    'title': meta.display_title,
                    'chart_type': meta.recommended_chart,
                    'x': x_pos,
                    'y': y_pos,
                    'w': 6,
                    'h': 4,
                    'visible': True,
                    'order': idx,
                }
            )

        messages.success(request, f"Sample health database ingested! {len(created_metas)} tables and {total_rows} records generated.")
        return redirect('dashboard:index')

    except Exception as e:
        messages.error(request, f"Error generating sample dataset: {str(e)}")
        return redirect('ingestion:upload')


def _run_neon_sync_worker(batch_id: int, table_ids: List[int], user_id: int):
    """
    Background worker thread to execute batch Neon cloud sync.
    """
    from django.db import connection
    from django.contrib.auth import get_user_model
    from .neon_sync import NeonCloudSyncService
    UserModel = get_user_model()
    connection.close()

    try:
        user = UserModel.objects.get(id=user_id)
        batch = IngestionBatch.objects.get(id=batch_id)

        if not table_ids:
            metas = list(IngestedTableMetadata.objects.filter(user=user))
        else:
            metas = list(IngestedTableMetadata.objects.filter(user=user, id__in=table_ids))

        sync_service = NeonCloudSyncService(user=user)
        result = sync_service.sync_tables_batch(metas, batch_log_holder=batch)

    except Exception as e:
        try:
            connection.close()
            batch = IngestionBatch.objects.get(id=batch_id)
            batch.status = IngestionBatch.STATUS_FAILED
            batch.status_message = f"Neon Sync Error: {str(e)}"
            batch.log += f"\n[ERROR] Neon sync failed: {str(e)}"
            batch.save()
        except Exception:
            pass


@login_required
@require_POST
def sync_selected_to_neon_api(request):
    """
    Initiates asynchronous bulk or selected table sync to Neon PostgreSQL.
    """
    import threading

    raw_table_ids = request.POST.getlist('table_ids')
    sync_all = request.POST.get('sync_all') == 'true'

    if sync_all or not raw_table_ids:
        table_ids = []
        table_count = IngestedTableMetadata.objects.filter(user=request.user).count()
        label = f"Bulk Sync: All {table_count} tables to Neon Cloud"
    else:
        table_ids = [int(tid) for tid in raw_table_ids if tid.isdigit()]
        label = f"Selected Sync: {len(table_ids)} tables to Neon Cloud"

    batch = IngestionBatch.objects.create(
        user=request.user,
        filename=label,
        status=IngestionBatch.STATUS_PROCESSING,
        progress_percent=5,
        status_message="Connecting to Neon Cloud & generating schema DDL..."
    )

    worker_thread = threading.Thread(
        target=_run_neon_sync_worker,
        args=(batch.id, table_ids, request.user.id)
    )
    worker_thread.daemon = True
    worker_thread.start()

    return render(request, 'ingestion/partials/migration_progress.html', {'batch': batch})


@login_required
@require_POST
def sync_single_table_api(request, meta_id):
    """
    1-Click sync for an individual table to Neon PostgreSQL.
    """
    from .neon_sync import NeonCloudSyncService
    meta = get_object_or_404(IngestedTableMetadata, id=meta_id, user=request.user)

    try:
        service = NeonCloudSyncService(user=request.user)
        rows_synced = service.sync_table(meta)
        
        response = render(request, 'ingestion/partials/neon_sync_badge.html', {'meta': meta})
        response['HX-Trigger'] = f'{{"showToast": {{"message": "Table \'{meta.display_title or meta.source_table_name}\' synced to Neon ({rows_synced} rows)!", "type": "success"}}}}'
        return response
    except Exception as e:
        response = render(request, 'ingestion/partials/neon_sync_badge.html', {'meta': meta, 'error': str(e)})
        response['HX-Trigger'] = f'{{"showToast": {{"message": "Sync failed: {str(e)}", "type": "error"}}}}'
        return response


@login_required
def neon_sync_hub_view(request):
    """
    Dedicated Neon Cloud Sync Hub to review local vs cloud tables and trigger bulk or selected sync.
    """
    tables = IngestedTableMetadata.objects.filter(user=request.user).order_by('source_table_name')
    total_tables = tables.count()
    synced_tables = tables.filter(is_synced_to_neon=True).count()
    total_rows = sum(t.row_count for t in tables)
    synced_rows = sum(t.neon_row_count for t in tables if t.is_synced_to_neon)

    return render(request, 'ingestion/neon_sync_hub.html', {
        'tables': tables,
        'total_tables': total_tables,
        'synced_tables': synced_tables,
        'total_rows': total_rows,
        'synced_rows': synced_rows,
        'neon_configured': bool(os.getenv('DATABASE_URL')),
    })


@login_required
def batch_history_view(request):
    batches = IngestionBatch.objects.filter(user=request.user)
    return render(request, 'ingestion/history.html', {'batches': batches})
