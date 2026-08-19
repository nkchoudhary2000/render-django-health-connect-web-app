from django.urls import path
from . import views

app_name = 'ingestion'

urlpatterns = [
    path('upload/', views.upload_view, name='upload'),
    path('api/inspect/', views.upload_and_inspect_api, name='inspect_api'),
    path('api/migrate/', views.execute_migration_api, name='migrate_api'),
    path('api/progress/<int:batch_id>/', views.migration_progress_api, name='progress_api'),
    path('api/sync-neon/', views.sync_selected_to_neon_api, name='sync_selected_neon'),
    path('api/sync-table/<int:meta_id>/', views.sync_single_table_api, name='sync_single_table'),
    path('sync-hub/', views.neon_sync_hub_view, name='sync_hub'),
    path('api/sample/', views.generate_sample_api, name='generate_sample'),
    path('history/', views.batch_history_view, name='history'),
]
