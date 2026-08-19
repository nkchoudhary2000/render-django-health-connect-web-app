import os
import datetime
from django.contrib.auth import get_user_model
from celery import shared_task
from .models import BackupLog
from .exporter import HealthDataExporter
from .drive_client import GoogleDriveClient

User = get_user_model()

@shared_task
def perform_user_backup(user_id: int, backup_type: str = BackupLog.TYPE_AUTO_DAILY, destination: str = BackupLog.DEST_DRIVE):
    """
    Executes automated backup for a user, stores log, and uploads to Google Drive if configured.
    """
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return {'status': 'error', 'message': 'User not found'}

    exporter = HealthDataExporter(user)
    
    # Generate backup file
    if backup_type == BackupLog.TYPE_MANUAL_SQL:
        file_path = exporter.export_sql_gz()
        mime_type = 'application/gzip'
    elif backup_type == BackupLog.TYPE_MANUAL_CSV:
        file_path = exporter.export_csv_zip()
        mime_type = 'application/zip'
    else:
        file_path = exporter.export_sqlite()
        mime_type = 'application/x-sqlite3'

    file_name = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)

    log = BackupLog.objects.create(
        user=user,
        backup_type=backup_type,
        file_name=file_name,
        file_size=file_size,
        storage_destination=destination,
        status=BackupLog.STATUS_IN_PROGRESS
    )

    try:
        drive_file_id = None
        if destination == BackupLog.DEST_DRIVE:
            client = GoogleDriveClient(user)
            if client.is_connected():
                folder_id = user.google_drive_folder_id
                upload_res = client.upload_file(file_path, folder_id=folder_id, mime_type=mime_type)
                drive_file_id = upload_res.get('id')
                log.google_drive_file_id = drive_file_id
                log.google_drive_folder_id = folder_id
            else:
                log.error_message = "Google Drive is not linked. Saved locally only."

        log.status = BackupLog.STATUS_COMPLETED
        log.save()

        user.last_backup_at = datetime.datetime.now(datetime.timezone.utc)
        user.save(update_fields=['last_backup_at'])

        return {'status': 'success', 'file_name': file_name, 'drive_file_id': drive_file_id}

    except Exception as e:
        log.status = BackupLog.STATUS_FAILED
        log.error_message = str(e)
        log.save()
        return {'status': 'failed', 'error': str(e)}


@shared_task
def run_all_scheduled_backups():
    """
    Finds all users with auto_backup_enabled = True and triggers backups.
    """
    users = User.objects.filter(auto_backup_enabled=True)
    results = []
    for u in users:
        res = perform_user_backup(u.id, backup_type=BackupLog.TYPE_AUTO_DAILY, destination=BackupLog.DEST_DRIVE)
        results.append({'user_id': u.id, 'result': res})
    return results
