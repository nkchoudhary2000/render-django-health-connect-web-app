from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.index, name='index'),
    path('api/clear/', views.clear_dashboard_api, name='clear_dashboard'),
    path('api/customize-metrics/', views.customize_dashboard_metrics_api, name='customize_metrics'),
    path('api/top-kpis/', views.update_top_kpis_api, name='update_top_kpis'),
    path('api/table/<int:table_id>/columns/', views.table_columns_api, name='table_columns'),
    path('api/save-layout/', views.save_layout_api, name='save_layout'),
    path('api/widget/<int:widget_id>/toggle/', views.toggle_widget_visibility_api, name='toggle_widget'),
    path('api/widget/<int:widget_id>/chart-type/', views.change_widget_chart_type_api, name='change_chart_type'),
    path('api/widget/<int:widget_id>/config/', views.update_widget_config_api, name='update_widget_config'),
    path('api/widget/<int:widget_id>/config-modal/', views.widget_config_modal_partial, name='widget_config_modal'),
    path('api/widget/<int:widget_id>/data/', views.widget_data_api, name='widget_data'),
    
    # Data Explorer & Inline Editing
    path('explorer/', views.data_explorer_view, name='explorer'),
    path('api/table/<int:table_id>/rows/', views.table_rows_partial, name='table_rows'),
    path('api/table/<int:table_id>/edit-cell/', views.inline_edit_form_partial, name='edit_cell_form'),
    path('api/table/<int:table_id>/update-cell/', views.inline_update_cell_api, name='update_cell'),
    path('api/table/<int:table_id>/toggle-favorite/', views.toggle_table_favorite_api, name='toggle_table_favorite'),
]
