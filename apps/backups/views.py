import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, FileResponse, JsonResponse
from django.views.decorators.http import require_POST
from django.contrib import messages

from .models import BackupLog
from .exporter import HealthDataExporter
from .drive_client import GoogleDriveClient
from .tasks import perform_user_backup

@login_required
def backups_index_view(request):
    user = request.user
    drive_client = GoogleDriveClient(user)
    is_drive_connected = drive_client.is_connected()
    
    drive_folders = []
    if is_drive_connected:
        drive_folders = drive_client.list_folders()

    backup_logs = BackupLog.objects.filter(user=user)

    context = {
        'is_drive_connected': is_drive_connected,
        'drive_folders': drive_folders,
        'backup_logs': backup_logs,
        'user': user,
    }
    return render(request, 'backups/index.html', context)


@login_required
@require_POST
def trigger_backup_api(request):
    """
    Handles immediate manual backup.
    """
    user = request.user
    export_format = request.POST.get('format', 'sqlite')
    destination = request.POST.get('destination', 'local')

    type_mapping = {
        'sqlite': BackupLog.TYPE_MANUAL_SQLITE,
        'sql': BackupLog.TYPE_MANUAL_SQL,
        'csv': BackupLog.TYPE_MANUAL_CSV,
    }
    backup_type = type_mapping.get(export_format, BackupLog.TYPE_MANUAL_SQLITE)

    if destination == 'local':
        exporter = HealthDataExporter(user)
        if export_format == 'sql':
            file_path = exporter.export_sql_gz()
            content_type = 'application/gzip'
        elif export_format == 'csv':
            file_path = exporter.export_csv_zip()
            content_type = 'application/zip'
        else:
            file_path = exporter.export_sqlite()
            content_type = 'application/x-sqlite3'

        file_name = os.path.basename(file_path)
        file_size = os.path.getsize(file_path)

        BackupLog.objects.create(
            user=user,
            backup_type=backup_type,
            file_name=file_name,
            file_size=file_size,
            storage_destination=BackupLog.DEST_LOCAL,
            status=BackupLog.STATUS_COMPLETED
        )

        response = FileResponse(open(file_path, 'rb'), content_type=content_type)
        response['Content-Disposition'] = f'attachment; filename="{file_name}"'
        return response

    else:
        # Push to Google Drive
        res = perform_user_backup(user.id, backup_type=backup_type, destination=BackupLog.DEST_DRIVE)
        if res.get('status') == 'success':
            messages.success(request, f"Backup successfully uploaded to Google Drive: {res.get('file_name')}")
        else:
            messages.error(request, f"Drive backup failed: {res.get('error')}")
        return redirect('backups:index')


@login_required
@require_POST
def save_drive_settings_api(request):
    user = request.user
    folder_id = request.POST.get('google_drive_folder_id', '').strip()
    auto_backup = request.POST.get('auto_backup_enabled') == 'on'
    frequency = request.POST.get('backup_frequency', 'DAILY')

    user.google_drive_folder_id = folder_id
    user.auto_backup_enabled = auto_backup
    user.backup_frequency = frequency
    user.save(update_fields=['google_drive_folder_id', 'auto_backup_enabled', 'backup_frequency'])

    messages.success(request, "Google Drive backup settings saved.")
    return redirect('backups:index')


@login_required
@require_POST
def create_drive_folder_api(request):
    user = request.user
    drive_client = GoogleDriveClient(user)
    folder_name = request.POST.get('folder_name', 'HealthConnect Studio Backups')

    folder_id = drive_client.create_folder(folder_name)
    if folder_id:
        user.google_drive_folder_id = folder_id
        user.google_drive_folder_name = folder_name
        user.save(update_fields=['google_drive_folder_id', 'google_drive_folder_name'])
        messages.success(request, f'Created folder "{folder_name}" on Google Drive!')
    else:
        messages.error(request, "Could not create folder. Ensure Google Drive is connected.")

    return redirect('backups:index')
