from apps.ingestion.models import IngestedTableMetadata
from apps.dashboard.models import DashboardWidget

def user_workspace_context(request):
    if not request.user.is_authenticated:
        return {}

    user = request.user
    table_count = IngestedTableMetadata.objects.filter(user=user).count()
    active_widgets_count = DashboardWidget.objects.filter(user=user, visible=True).count()
    
    return {
        'workspace_table_count': table_count,
        'workspace_widgets_count': active_widgets_count,
        'current_user': user,
    }
