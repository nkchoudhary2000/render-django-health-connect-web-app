from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.db import connection
from django.views.decorators.http import require_POST

from apps.ingestion.models import IngestedTableMetadata, IngestionBatch
from apps.backups.models import BackupLog

User = get_user_model()

def is_admin_user(user):
    return user.is_authenticated and (user.is_superuser or user.is_staff or user.role == User.ROLE_ADMIN)


@user_passes_test(is_admin_user, login_url='/auth/login/')
def admin_overview_view(request):
    """
    Dedicated Admin Dashboard with system stats and health telemetry.
    """
    total_users = User.objects.count()
    admin_users = User.objects.filter(is_superuser=True).count()
    total_tables = IngestedTableMetadata.objects.count()
    total_records = sum(t.row_count for t in IngestedTableMetadata.objects.all())
    total_backups = BackupLog.objects.count()

    # DB Size estimation
    db_size_str = "N/A"
    try:
        with connection.cursor() as cursor:
            if connection.vendor == 'postgresql':
                cursor.execute("SELECT pg_size_pretty(pg_database_size(current_database()));")
                db_size_str = cursor.fetchone()[0]
            else:
                db_size_str = "Local SQLite"
    except Exception:
        pass

    recent_users = User.objects.order_by('-date_joined')[:5]
    recent_ingestions = IngestionBatch.objects.select_related('user').order_by('-created_at')[:5]
    recent_backups = BackupLog.objects.select_related('user').order_by('-created_at')[:5]

    context = {
        'total_users': total_users,
        'admin_users': admin_users,
        'total_tables': total_tables,
        'total_records': total_records,
        'total_backups': total_backups,
        'db_size': db_size_str,
        'recent_users': recent_users,
        'recent_ingestions': recent_ingestions,
        'recent_backups': recent_backups,
        'db_vendor': connection.vendor,
    }
    return render(request, 'admin_panel/index.html', context)


@user_passes_test(is_admin_user, login_url='/auth/login/')
def admin_users_view(request):
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'admin_panel/users.html', {'users': users})


@user_passes_test(is_admin_user, login_url='/auth/login/')
@require_POST
def admin_update_user_role_api(request, user_id):
    target_user = get_object_or_404(User, id=user_id)
    new_role = request.POST.get('role')
    
    if new_role in (User.ROLE_ADMIN, User.ROLE_MEMBER, User.ROLE_VIEWER):
        target_user.role = new_role
        if new_role == User.ROLE_ADMIN:
            target_user.is_staff = True
        else:
            if not target_user.is_superuser:
                target_user.is_staff = False
        target_user.save()
        messages.success(request, f"Updated role for {target_user.email} to {new_role}.")
    
    return redirect('admin_panel:users')


@user_passes_test(is_admin_user, login_url='/auth/login/')
def admin_tables_view(request):
    tables = IngestedTableMetadata.objects.select_related('user').all().order_by('-created_at')
    return render(request, 'admin_panel/tables.html', {'tables': tables})


@user_passes_test(is_admin_user, login_url='/auth/login/')
def admin_audit_logs_view(request):
    ingestion_batches = IngestionBatch.objects.select_related('user').all()[:50]
    backup_logs = BackupLog.objects.select_related('user').all()[:50]

    context = {
        'ingestion_batches': ingestion_batches,
        'backup_logs': backup_logs,
    }
    return render(request, 'admin_panel/audit_logs.html', context)


@user_passes_test(is_admin_user, login_url='/auth/login/')
@require_POST
def admin_wipe_database_api(request):
    """
    Wipes clean all dynamic health tables, ingestion metadata, batches, and widgets
    from both local SQLite and remote Neon PostgreSQL while preserving users.
    """
    import os
    import shutil
    import psycopg2
    from apps.dashboard.models import DashboardWidget
    from django.conf import settings

    dropped_tables_count = 0

    # 1. Drop dynamic tables from local database
    try:
        with connection.cursor() as cursor:
            if connection.vendor == 'sqlite':
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'hc_%';")
                tables = [r[0] for r in cursor.fetchall()]
                for t in tables:
                    cursor.execute(f'DROP TABLE IF EXISTS "{t}";')
                    dropped_tables_count += 1
            elif connection.vendor == 'postgresql':
                cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE 'hc_%';")
                tables = [r[0] for r in cursor.fetchall()]
                for t in tables:
                    cursor.execute(f'DROP TABLE IF EXISTS "{t}" CASCADE;')
                    dropped_tables_count += 1
    except Exception as e:
        messages.warning(request, f"Warning during local table drop: {str(e)}")

    # 2. Drop dynamic tables from Neon PostgreSQL (if configured)
    neon_url = os.getenv('DATABASE_URL')
    if neon_url:
        try:
            conn = psycopg2.connect(neon_url)
            with conn.cursor() as cur:
                cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE 'hc_%';")
                neon_tables = [r[0] for r in cur.fetchall()]
                for t in neon_tables:
                    cur.execute(f'DROP TABLE IF EXISTS "{t}" CASCADE;')
            conn.commit()
            conn.close()
        except Exception as e:
            pass

    # 3. Clean up metadata models
    table_meta_count = IngestedTableMetadata.objects.count()
    batch_count = IngestionBatch.objects.count()
    widget_count = DashboardWidget.objects.count()

    DashboardWidget.objects.all().delete()
    IngestedTableMetadata.objects.all().delete()
    IngestionBatch.objects.all().delete()
    BackupLog.objects.all().delete()

    # 4. Clean up temp uploads and samples
    temp_dir = os.path.join(settings.MEDIA_ROOT, 'temp_uploads')
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)

    messages.success(
        request, 
        f"Database wiped clean! Dropped {dropped_tables_count} dynamic tables, removed {table_meta_count} table schemas, {batch_count} ingestion batches, and {widget_count} dashboard widgets."
    )
    return redirect('admin_panel:overview')
