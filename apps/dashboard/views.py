import json
import datetime
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST, require_GET
from django.db import connection
from django.core.paginator import Paginator

from apps.ingestion.models import IngestedTableMetadata
from .models import DashboardWidget

def calculate_user_top_kpis(user, all_tables):
    """
    Calculates the 4 Top KPI cards based on user's custom settings or smart auto-detection.
    """
    custom_kpis = user.top_kpis_config or []
    kpi_metrics = []

    # Map tables by ID for fast lookup
    table_map = {t.id: t for t in all_tables}

    if custom_kpis and len(custom_kpis) > 0:
        for idx, kpi_cfg in enumerate(custom_kpis[:4]):
            table_id = kpi_cfg.get('table_id')
            col_name = kpi_cfg.get('column_name')
            agg_type = kpi_cfg.get('aggregation', 'latest').lower()
            title = kpi_cfg.get('title')
            unit = kpi_cfg.get('unit', '')
            icon = kpi_cfg.get('icon', 'activity')
            color = kpi_cfg.get('color', 'emerald')

            tbl = table_map.get(int(table_id)) if table_id else None
            if not tbl or not col_name:
                continue

            pg_table = tbl.pg_table_name
            val_display = "--"
            sub_display = f"Source: {tbl.display_title or tbl.source_table_name}"

            try:
                with connection.cursor() as cur:
                    if agg_type == 'avg':
                        cur.execute(f'SELECT AVG("{col_name}") FROM "{pg_table}" WHERE "__user_id" = %s AND "{col_name}" IS NOT NULL', [user.id])
                        row = cur.fetchone()
                        if row and row[0] is not None:
                            val_display = f"{round(float(row[0]), 1)} {unit}".strip()
                            sub_display = f"Average {col_name}"
                    elif agg_type == 'sum':
                        cur.execute(f'SELECT SUM("{col_name}") FROM "{pg_table}" WHERE "__user_id" = %s AND "{col_name}" IS NOT NULL', [user.id])
                        row = cur.fetchone()
                        if row and row[0] is not None:
                            val_display = f"{round(float(row[0]), 1):,} {unit}".strip()
                            sub_display = f"Total Sum {col_name}"
                    elif agg_type == 'max':
                        cur.execute(f'SELECT MAX("{col_name}") FROM "{pg_table}" WHERE "__user_id" = %s AND "{col_name}" IS NOT NULL', [user.id])
                        row = cur.fetchone()
                        if row and row[0] is not None:
                            val_display = f"{round(float(row[0]), 1)} {unit}".strip()
                            sub_display = f"Peak / Max {col_name}"
                    elif agg_type == 'min':
                        cur.execute(f'SELECT MIN("{col_name}") FROM "{pg_table}" WHERE "__user_id" = %s AND "{col_name}" IS NOT NULL', [user.id])
                        row = cur.fetchone()
                        if row and row[0] is not None:
                            val_display = f"{round(float(row[0]), 1)} {unit}".strip()
                            sub_display = f"Min {col_name}"
                    else: # latest
                        cur.execute(f'SELECT "{col_name}" FROM "{pg_table}" WHERE "__user_id" = %s AND "{col_name}" IS NOT NULL ORDER BY "__hc_id" DESC LIMIT 1', [user.id])
                        row = cur.fetchone()
                        if row and row[0] is not None:
                            try:
                                v_num = float(row[0])
                                val_display = f"{round(v_num, 1)} {unit}".strip()
                            except (ValueError, TypeError):
                                val_display = f"{str(row[0])} {unit}".strip()
                            sub_display = f"Latest {col_name}"
            except Exception:
                val_display = "--"

            kpi_metrics.append({
                'slot': idx + 1,
                'title': title or f"{tbl.display_title or tbl.source_table_name} ({col_name})",
                'value': val_display,
                'subtitle': sub_display,
                'icon': icon,
                'color': color,
                'table_id': tbl.id,
                'column_name': col_name,
                'aggregation': agg_type,
                'unit': unit,
            })

    # If no custom KPI config exists or fewer than 4, fill remaining with smart defaults
    if len(kpi_metrics) < 4:
        active_tables = [t for t in all_tables if t.row_count > 0]
        used_table_ids = {k.get('table_id') for k in kpi_metrics if k.get('table_id')}

        for tbl in active_tables:
            if len(kpi_metrics) >= 4:
                break
            if tbl.id in used_table_ids:
                continue

            stats = tbl.stats_cache or {}
            val_col = tbl.value_column or (tbl.columns_schema[0]['clean_name'] if tbl.columns_schema else 'value')
            
            if tbl.detected_category == IngestedTableMetadata.CATEGORY_HEART_RATE:
                kpi_metrics.append({
                    'slot': len(kpi_metrics) + 1,
                    'title': tbl.display_title or 'Heart Rate',
                    'value': f"{stats.get('latest', '--')} bpm",
                    'subtitle': f"Avg: {stats.get('avg', '--')} bpm",
                    'icon': 'heart',
                    'color': 'rose',
                    'table_id': tbl.id,
                    'column_name': val_col,
                    'aggregation': 'latest',
                    'unit': 'bpm',
                })
            elif tbl.detected_category == IngestedTableMetadata.CATEGORY_STEPS:
                kpi_metrics.append({
                    'slot': len(kpi_metrics) + 1,
                    'title': tbl.display_title or 'Total Steps',
                    'value': f"{tbl.row_count:,} steps",
                    'subtitle': f"Latest: {stats.get('latest', '--')} count",
                    'icon': 'footsteps',
                    'color': 'emerald',
                    'table_id': tbl.id,
                    'column_name': val_col,
                    'aggregation': 'sum',
                    'unit': 'steps',
                })
            elif tbl.detected_category == IngestedTableMetadata.CATEGORY_CALORIES:
                kpi_metrics.append({
                    'slot': len(kpi_metrics) + 1,
                    'title': tbl.display_title or 'Active Energy',
                    'value': f"{stats.get('avg', '--')} kcal",
                    'subtitle': f"Peak: {stats.get('max', '--')} kcal",
                    'icon': 'flame',
                    'color': 'amber',
                    'table_id': tbl.id,
                    'column_name': val_col,
                    'aggregation': 'avg',
                    'unit': 'kcal',
                })
            elif tbl.detected_category == IngestedTableMetadata.CATEGORY_BLOOD_PRESSURE:
                kpi_metrics.append({
                    'slot': len(kpi_metrics) + 1,
                    'title': tbl.display_title or 'Blood Pressure',
                    'value': f"{stats.get('latest', '--')} mmHg",
                    'subtitle': 'Systolic / Diastolic',
                    'icon': 'pulse',
                    'color': 'sky',
                    'table_id': tbl.id,
                    'column_name': val_col,
                    'aggregation': 'latest',
                    'unit': 'mmHg',
                })
            else:
                kpi_metrics.append({
                    'slot': len(kpi_metrics) + 1,
                    'title': tbl.display_title or tbl.source_table_name,
                    'value': f"{stats.get('latest', tbl.row_count)}",
                    'subtitle': f"{tbl.row_count} total records",
                    'icon': 'activity',
                    'color': 'teal',
                    'table_id': tbl.id,
                    'column_name': val_col,
                    'aggregation': 'latest',
                    'unit': '',
                })
            used_table_ids.add(tbl.id)

    return kpi_metrics[:4]


@login_required
def index(request):
    """
    Main Dynamic Dashboard with GridStack.js widgets and top KPI cards.
    Gracefully filters out deleted or missing tables and supports custom user metric selection.
    """
    raw_widgets = DashboardWidget.objects.filter(user=request.user, visible=True).select_related('table_metadata')
    all_tables = IngestedTableMetadata.objects.filter(user=request.user)
    
    # Gracefully verify that referenced table metadata exists
    valid_widgets = []
    for w in raw_widgets:
        if not w.table_metadata:
            continue
        valid_widgets.append(w)

    # Separate tables into active tables (> 0 rows) and empty tables (0 rows)
    active_tables = [t for t in all_tables if t.row_count > 0]
    empty_tables = [t for t in all_tables if t.row_count == 0]

    # Calculate top summary metrics (Customized or Auto-Detected)
    kpi_metrics = calculate_user_top_kpis(request.user, all_tables)

    # Set of visible table IDs for the custom metric selector modal
    visible_table_ids = set(w.table_metadata_id for w in valid_widgets)

    context = {
        'widgets': valid_widgets,
        'all_tables': all_tables,
        'active_tables': active_tables,
        'empty_tables': empty_tables,
        'visible_table_ids': visible_table_ids,
        'kpi_metrics': kpi_metrics,
        'custom_kpis': request.user.top_kpis_config or [],
        'total_tables': all_tables.count(),
        'total_active_tables': len(active_tables),
        'total_empty_tables': len(empty_tables),
    }
    return render(request, 'dashboard/index.html', context)


@login_required
@require_POST
def update_top_kpis_api(request):
    """
    Saves the user's custom Top 4 KPI Dashboard Cards configuration.
    """
    kpis_config = []
    for i in range(1, 5):
        table_id = request.POST.get(f'kpi_{i}_table_id')
        col_name = request.POST.get(f'kpi_{i}_column_name')
        agg_type = request.POST.get(f'kpi_{i}_aggregation', 'latest')
        title = request.POST.get(f'kpi_{i}_title', '').strip()
        unit = request.POST.get(f'kpi_{i}_unit', '').strip()
        icon = request.POST.get(f'kpi_{i}_icon', 'activity')
        color = request.POST.get(f'kpi_{i}_color', 'emerald')

        if table_id and col_name:
            try:
                kpis_config.append({
                    'slot': i,
                    'table_id': int(table_id),
                    'column_name': col_name,
                    'aggregation': agg_type,
                    'title': title,
                    'unit': unit,
                    'icon': icon,
                    'color': color,
                })
            except (ValueError, TypeError):
                pass

    request.user.top_kpis_config = kpis_config
    request.user.save(update_fields=['top_kpis_config'])
    return redirect('dashboard:index')


@login_required
@require_GET
def table_columns_api(request, table_id):
    """
    Returns JSON list of columns for a selected table to dynamically populate column pickers.
    """
    tbl = get_object_or_404(IngestedTableMetadata, id=table_id, user=request.user)
    cols = [
        {'name': c['clean_name'], 'type': c['pg_type']}
        for c in (tbl.columns_schema or [])
        if c['clean_name'] not in ('__user_id', '__hc_id')
    ]
    return JsonResponse({'columns': cols, 'display_title': tbl.display_title or tbl.source_table_name})


@login_required
@require_POST
def clear_dashboard_api(request):
    """
    Cleans / clears the entire dashboard by hiding all widgets.
    """
    DashboardWidget.objects.filter(user=request.user).update(visible=False)
    return redirect('dashboard:index')


@login_required
@require_POST
def customize_dashboard_metrics_api(request):
    """
    Updates the list of visible dashboard widgets based on user selection.
    Persists choices and creates widgets for new selections.
    """
    selected_table_ids = request.POST.getlist('table_ids')
    selected_ids_int = set()
    for tid in selected_table_ids:
        try:
            selected_ids_int.add(int(tid))
        except (ValueError, TypeError):
            pass

    # Hide unselected widgets
    DashboardWidget.objects.filter(user=request.user).exclude(table_metadata_id__in=selected_ids_int).update(visible=False)

    # Show or create selected widgets
    user_tables = IngestedTableMetadata.objects.filter(user=request.user, id__in=selected_ids_int)
    for idx, tbl in enumerate(user_tables):
        widget, created = DashboardWidget.objects.get_or_create(
            user=request.user,
            table_metadata=tbl,
            defaults={
                'title': tbl.display_title or tbl.source_table_name,
                'chart_type': tbl.recommended_chart or 'spline_area',
                'w': 6,
                'h': 4,
                'x': (idx % 2) * 6,
                'y': (idx // 2) * 4,
                'visible': True
            }
        )
        if not created and not widget.visible:
            widget.visible = True
            widget.save(update_fields=['visible'])

    return redirect('dashboard:index')


@login_required
@require_POST
def save_layout_api(request):
    """
    Saves GridStack widget coordinates (x, y, w, h, visible, chart_type).
    """
    try:
        data = json.loads(request.body)
        items = data.get('items', [])

        for item in items:
            widget_id = item.get('id')
            if not widget_id:
                continue

            DashboardWidget.objects.filter(id=widget_id, user=request.user).update(
                x=item.get('x', 0),
                y=item.get('y', 0),
                w=item.get('w', 6),
                h=item.get('h', 4),
                chart_type=item.get('chart_type', 'spline_area'),
                visible=item.get('visible', True)
            )

        return JsonResponse({'status': 'success', 'saved_items': len(items)})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


@login_required
@require_POST
def toggle_widget_visibility_api(request, widget_id):
    """
    Toggles widget visibility on/off.
    """
    widget = get_object_or_404(DashboardWidget, id=widget_id, user=request.user)
    widget.visible = not widget.visible
    widget.save(update_fields=['visible'])
    return JsonResponse({'status': 'success', 'visible': widget.visible, 'widget_id': widget.id})


@login_required
@require_POST
def change_widget_chart_type_api(request, widget_id):
    """
    Changes widget chart type (e.g. from spline_area to bar_chart).
    """
    widget = get_object_or_404(DashboardWidget, id=widget_id, user=request.user)
    chart_type = request.POST.get('chart_type')
    if chart_type:
        widget.chart_type = chart_type
        widget.save(update_fields=['chart_type'])
    return JsonResponse({'status': 'success', 'chart_type': widget.chart_type})


import dateutil.parser as date_parser

def _format_date_val(val):
    """
    Formats timestamps, epoch numbers (seconds/ms/us/ns), and ISO strings into clean readable date-times.
    """
    if val is None or val == '':
        return ''
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.strftime('%Y-%m-%d %H:%M:%S')
    val_str = str(val).strip()
    clean_num_str = val_str.replace('.', '', 1)
    if clean_num_str.isdigit() and len(val_str.split('.')[0]) >= 9:
        try:
            num = float(val_str)
            if num > 1e17:  # Nanoseconds
                dt = datetime.datetime.fromtimestamp(num / 1e9, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            elif num > 1e14:  # Microseconds
                dt = datetime.datetime.fromtimestamp(num / 1e6, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            elif num > 1e11:  # Milliseconds
                dt = datetime.datetime.fromtimestamp(num / 1000.0, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            elif 1e9 <= num <= 3e9:  # Seconds
                dt = datetime.datetime.fromtimestamp(num, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            pass
    try:
        dt = date_parser.parse(val_str)
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        return val_str[:19]


def _parse_to_datetime(val):
    """
    Parses timestamps, epoch numbers (nanoseconds, microseconds, milliseconds, seconds), and ISO strings into datetime objects.
    """
    if val is None or val == '':
        return None
    if isinstance(val, datetime.datetime):
        return val if val.tzinfo else val.replace(tzinfo=datetime.timezone.utc)
    if isinstance(val, datetime.date):
        return datetime.datetime(val.year, val.month, val.day, tzinfo=datetime.timezone.utc)
    val_str = str(val).strip()
    clean_num = val_str.replace('.', '', 1)
    if clean_num.isdigit() and len(val_str.split('.')[0]) >= 9:
        try:
            num = float(val_str)
            if num > 1e17:  # Nanoseconds
                return datetime.datetime.fromtimestamp(num / 1e9, tz=datetime.timezone.utc)
            elif num > 1e14:  # Microseconds
                return datetime.datetime.fromtimestamp(num / 1e6, tz=datetime.timezone.utc)
            elif num > 1e11:  # Milliseconds
                return datetime.datetime.fromtimestamp(num / 1000.0, tz=datetime.timezone.utc)
            elif 1e9 <= num <= 3e9:  # Seconds
                return datetime.datetime.fromtimestamp(num, tz=datetime.timezone.utc)
        except Exception:
            pass
    try:
        dt = date_parser.parse(val_str)
        return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
    except Exception:
        return None


@login_required
@require_GET
def widget_config_modal_partial(request, widget_id):
    """
    HTMX partial returning the Graph & Column manipulation modal for a widget.
    """
    widget = get_object_or_404(DashboardWidget, id=widget_id, user=request.user)
    meta = widget.table_metadata
    cfg = widget.custom_config or {}

    available_cols = meta.columns_schema or []
    current_time_col = cfg.get('time_column') or meta.time_column or '__imported_at'
    current_end_time_col = cfg.get('end_time_column') or ''
    if not current_end_time_col:
        # Check if table has end_time
        for c in available_cols:
            if 'end' in c['clean_name'].lower() and 'time' in c['clean_name'].lower():
                current_end_time_col = c['clean_name']
                break

    current_val_col = cfg.get('value_column') or meta.value_column or (available_cols[0]['clean_name'] if available_cols else '')
    current_sec_col = cfg.get('secondary_value_column') or meta.secondary_value_column or ''
    current_interval = cfg.get('time_interval', 'daily')
    current_agg = cfg.get('aggregation', 'auto')
    current_date_preset = cfg.get('date_preset', 'all')
    current_date_from = cfg.get('date_from', '')
    current_date_to = cfg.get('date_to', '')
    current_limit = cfg.get('record_limit', 500)
    current_sort = cfg.get('sort_order', 'ASC')

    context = {
        'widget': widget,
        'table_meta': meta,
        'columns': available_cols,
        'current_time_col': current_time_col,
        'current_end_time_col': current_end_time_col,
        'current_val_col': current_val_col,
        'current_sec_col': current_sec_col,
        'current_interval': current_interval,
        'current_agg': current_agg,
        'current_date_preset': current_date_preset,
        'current_date_from': current_date_from,
        'current_date_to': current_date_to,
        'current_limit': current_limit,
        'current_sort': current_sort,
        'chart_types': DashboardWidget.CHART_TYPES,
    }
    return render(request, 'dashboard/partials/widget_config_modal.html', context)


@login_required
@require_POST
def update_widget_config_api(request, widget_id):
    """
    Saves customized column selections, chart type, interval aggregation, date filters, and query options for a widget.
    """
    widget = get_object_or_404(DashboardWidget, id=widget_id, user=request.user)
    
    title = request.POST.get('title', '').strip()
    chart_type = request.POST.get('chart_type', widget.chart_type)
    time_column = request.POST.get('time_column', '').strip()
    end_time_column = request.POST.get('end_time_column', '').strip()
    value_column = request.POST.get('value_column', '').strip()
    secondary_value_column = request.POST.get('secondary_value_column', '').strip()
    time_interval = request.POST.get('time_interval', 'daily').strip()
    aggregation = request.POST.get('aggregation', 'auto').strip()
    date_preset = request.POST.get('date_preset', 'all').strip()
    date_from = request.POST.get('date_from', '').strip()
    date_to = request.POST.get('date_to', '').strip()
    record_limit = request.POST.get('record_limit', '500')
    sort_order = request.POST.get('sort_order', 'ASC')

    try:
        limit_int = int(record_limit)
    except ValueError:
        limit_int = 500

    if sort_order not in ('ASC', 'DESC'):
        sort_order = 'ASC'

    if title:
        widget.title = title
    if chart_type:
        widget.chart_type = chart_type

    cfg = widget.custom_config or {}
    cfg['time_column'] = time_column
    cfg['end_time_column'] = end_time_column
    cfg['value_column'] = value_column
    cfg['secondary_value_column'] = secondary_value_column
    cfg['time_interval'] = time_interval
    cfg['aggregation'] = aggregation
    cfg['date_preset'] = date_preset
    cfg['date_from'] = date_from
    cfg['date_to'] = date_to
    cfg['record_limit'] = limit_int
    cfg['sort_order'] = sort_order

    widget.custom_config = cfg
    widget.save()

    return JsonResponse({
        'status': 'success',
        'widget_id': widget.id,
        'title': widget.title,
        'chart_type': widget.chart_type,
        'custom_config': cfg
    })


@login_required
@require_GET
def widget_data_api(request, widget_id):
    """
    Fetches and transforms table data for ApexCharts visualization.
    Implements intelligent multi-interval health aggregations (Daily, Weekly, Monthly, Raw)
    with date range filtering and automatic duration calculation for Sleep/Sessions.
    """
    widget = DashboardWidget.objects.filter(id=widget_id, user=request.user).select_related('table_metadata').first()
    if not widget or not widget.table_metadata:
        return JsonResponse({
            'chart_type': 'kpi',
            'series': [],
            'categories': [],
            'kpi': {'count': 0, 'avg': 0, 'min': 0, 'max': 0, 'latest': 0, 'sum': 0},
            'deleted': True
        })

    meta = widget.table_metadata
    pg_table = meta.pg_table_name
    chart_type = widget.chart_type or meta.recommended_chart
    cfg = widget.custom_config or {}

    time_col = cfg.get('time_column') or meta.time_column or '__imported_at'
    end_time_col = cfg.get('end_time_column') or ''
    val_col = cfg.get('value_column') or meta.value_column
    sec_val_col = cfg.get('secondary_value_column') or meta.secondary_value_column
    time_interval = cfg.get('time_interval', 'daily')
    aggregation = cfg.get('aggregation', 'auto')
    date_preset = cfg.get('date_preset', 'all')
    date_from = cfg.get('date_from', '')
    date_to = cfg.get('date_to', '')
    limit = int(cfg.get('record_limit', 500))
    sort_order = cfg.get('sort_order', 'ASC').upper()
    if sort_order not in ('ASC', 'DESC'):
        sort_order = 'ASC'

    try:
        with connection.cursor() as cursor:
            cursor.execute(f'SELECT * FROM "{pg_table}" WHERE "__user_id" = %s ORDER BY "__hc_id" ASC', [request.user.id])
            columns = [col[0] for col in cursor.description]
            raw_rows = cursor.fetchall()
    except Exception:
        return JsonResponse({
            'chart_type': chart_type,
            'series': [],
            'categories': [],
            'kpi': {'count': 0, 'avg': 0, 'min': 0, 'max': 0, 'latest': 0, 'sum': 0},
            'deleted': True
        })

    if not raw_rows:
        return JsonResponse({
            'chart_type': chart_type,
            'series': [],
            'categories': [],
            'kpi': {'count': 0, 'avg': 0, 'min': 0, 'max': 0, 'latest': 0, 'sum': 0}
        })

    # Auto-detect end_time_col if not set
    if not end_time_col:
        for c in columns:
            if 'end' in c.lower() and 'time' in c.lower():
                end_time_col = c
                break

    # Determine auto aggregation rule
    table_name_lower = (meta.source_table_name or '').lower() + ' ' + (meta.display_title or '').lower()
    if aggregation == 'auto':
        if 'sleep' in table_name_lower or (('start_time' in columns or time_col in columns) and end_time_col and not val_col):
            aggregation = 'duration_hours'
        elif any(k in table_name_lower for k in ('step', 'calorie', 'distance', 'energy', 'active_minutes', 'duration')):
            aggregation = 'sum'
        elif any(k in table_name_lower for k in ('rate', 'bpm', 'pressure', 'speed', 'oxygen', 'weight', 'temp')):
            aggregation = 'avg'
        else:
            aggregation = 'avg'

    # If val_col not in columns, find first reasonable numeric column
    if (not val_col or val_col not in columns) and aggregation != 'duration_hours':
        candidates = [c for c in columns if c not in ('__hc_id', '__user_id', '__imported_at', time_col, end_time_col)]
        val_col = candidates[0] if candidates else (columns[0] if columns else None)

    # Process and parse raw rows
    parsed_records = []
    for r in raw_rows:
        row_dict = dict(zip(columns, r))
        raw_x = row_dict.get(time_col) or row_dict.get('__imported_at')
        dt_obj = _parse_to_datetime(raw_x)
        if not dt_obj:
            continue

        # Compute metric value
        if aggregation == 'duration_hours':
            dt_end = _parse_to_datetime(row_dict.get(end_time_col)) if end_time_col else None
            if dt_end and dt_obj:
                dur_secs = max(0.0, (dt_end - dt_obj).total_seconds())
                y_val = round(dur_secs / 3600.0, 2)  # In Hours
            else:
                try:
                    y_val = round(float(row_dict.get(val_col) or 0) / 3600.0, 2)
                except (ValueError, TypeError):
                    y_val = 0.0
        else:
            raw_y = row_dict.get(val_col)
            try:
                y_val = float(raw_y) if raw_y is not None else None
            except (ValueError, TypeError):
                y_val = None

        # Secondary metric value
        sec_y_val = None
        if sec_val_col and sec_val_col in columns and sec_val_col != val_col:
            try:
                raw_sec = row_dict.get(sec_val_col)
                sec_y_val = float(raw_sec) if raw_sec is not None else None
            except (ValueError, TypeError):
                sec_y_val = None

        parsed_records.append({
            'dt': dt_obj,
            'y': y_val,
            'sec_y': sec_y_val,
            'raw_row': row_dict,
        })

    if not parsed_records:
        return JsonResponse({
            'chart_type': chart_type,
            'series': [],
            'categories': [],
            'kpi': {'count': 0, 'avg': 0, 'min': 0, 'max': 0, 'latest': 0, 'sum': 0}
        })

    # Sort parsed records by date
    parsed_records.sort(key=lambda x: x['dt'])

    # Apply Date Range Filtering
    max_date = parsed_records[-1]['dt'].date()
    if date_preset == '7d':
        start_bound = max_date - datetime.timedelta(days=7)
        parsed_records = [r for r in parsed_records if r['dt'].date() >= start_bound]
    elif date_preset == '30d':
        start_bound = max_date - datetime.timedelta(days=30)
        parsed_records = [r for r in parsed_records if r['dt'].date() >= start_bound]
    elif date_preset == '90d':
        start_bound = max_date - datetime.timedelta(days=90)
        parsed_records = [r for r in parsed_records if r['dt'].date() >= start_bound]
    elif date_preset == 'this_month':
        parsed_records = [r for r in parsed_records if r['dt'].year == max_date.year and r['dt'].month == max_date.month]
    elif date_preset == 'custom':
        if date_from:
            try:
                df = date_parser.parse(date_from).date()
                parsed_records = [r for r in parsed_records if r['dt'].date() >= df]
            except Exception:
                pass
        if date_to:
            try:
                dt_to = date_parser.parse(date_to).date()
                parsed_records = [r for r in parsed_records if r['dt'].date() <= dt_to]
            except Exception:
                pass

    # Bucket Aggregation Engine
    buckets = {}
    for rec in parsed_records:
        dt = rec['dt']
        if time_interval == 'raw':
            bucket_key = dt.strftime('%Y-%m-%d %H:%M:%S')
            bucket_label = dt.strftime('%b %d, %H:%M')
        elif time_interval == 'daily':
            bucket_key = dt.strftime('%Y-%m-%d')
            bucket_label = dt.strftime('%b %d, %Y')
        elif time_interval == 'weekly':
            bucket_key = dt.strftime('%Y-W%U')
            bucket_label = f"Wk {dt.strftime('%U')} ({dt.strftime('%b %d')})"
        elif time_interval == 'monthly':
            bucket_key = dt.strftime('%Y-%m')
            bucket_label = dt.strftime('%b %Y')
        else:
            bucket_key = dt.strftime('%Y-%m-%d')
            bucket_label = dt.strftime('%b %d, %Y')

        if bucket_key not in buckets:
            buckets[bucket_key] = {'label': bucket_label, 'values': [], 'sec_values': []}

        if rec['y'] is not None:
            buckets[bucket_key]['values'].append(rec['y'])
        if rec['sec_y'] is not None:
            buckets[bucket_key]['sec_values'].append(rec['sec_y'])

    # Aggregate buckets
    bucket_keys_sorted = sorted(buckets.keys())
    if sort_order == 'DESC':
        bucket_keys_sorted = list(reversed(bucket_keys_sorted))

    # Apply record limit
    if limit > 0 and len(bucket_keys_sorted) > limit:
        bucket_keys_sorted = bucket_keys_sorted[-limit:] if sort_order == 'ASC' else bucket_keys_sorted[:limit]

    def _calc_agg(vals, agg_type):
        if not vals:
            return 0.0
        if agg_type in ('sum', 'duration_hours'):
            return round(sum(vals), 2)
        elif agg_type == 'avg':
            return round(sum(vals) / len(vals), 2)
        elif agg_type == 'max':
            return round(max(vals), 2)
        elif agg_type == 'min':
            return round(min(vals), 2)
        elif agg_type == 'latest':
            return round(vals[-1], 2)
        elif agg_type == 'count':
            return len(vals)
        return round(sum(vals) / len(vals), 2)

    primary_plot_data = []
    sec_plot_data = []
    categories = []
    all_aggregated_vals = []

    for bkey in bucket_keys_sorted:
        bdata = buckets[bkey]
        agg_val = _calc_agg(bdata['values'], aggregation)
        all_aggregated_vals.append(agg_val)
        categories.append(bdata['label'])
        primary_plot_data.append({'x': bdata['label'], 'y': agg_val})

        if sec_val_col:
            sec_agg_val = _calc_agg(bdata['sec_values'], aggregation)
            sec_plot_data.append({'x': bdata['label'], 'y': sec_agg_val})

    # Metric unit and series title
    metric_unit = 'hrs' if aggregation == 'duration_hours' else ''
    series_name = (
        f"{meta.display_title or meta.source_table_name} ({'Total Hours' if aggregation == 'duration_hours' else aggregation.title()})"
    )

    # Compute overall KPI stats
    all_raw_vals = [r['y'] for r in parsed_records if r['y'] is not None]
    kpi_stats = {
        'count': len(parsed_records),
        'min': round(min(all_aggregated_vals), 2) if all_aggregated_vals else 0,
        'max': round(max(all_aggregated_vals), 2) if all_aggregated_vals else 0,
        'avg': round(sum(all_aggregated_vals) / len(all_aggregated_vals), 2) if all_aggregated_vals else 0,
        'sum': round(sum(all_aggregated_vals), 2) if all_aggregated_vals else 0,
        'latest': all_aggregated_vals[-1] if all_aggregated_vals else 0,
        'unit': metric_unit,
        'aggregation': aggregation,
        'time_interval': time_interval,
    }

    # Deliver data structured for the selected chart type
    if chart_type in ('spline_area', 'line'):
        series = [{'name': series_name, 'data': primary_plot_data}]
        if sec_plot_data:
            sec_name = (sec_val_col or 'Secondary Metric').replace('_', ' ').title()
            series.append({'name': sec_name, 'data': sec_plot_data})
        return JsonResponse({'chart_type': 'area', 'series': series, 'kpi': kpi_stats})

    elif chart_type == 'bar_chart':
        series = [{'name': series_name, 'data': [p['y'] for p in primary_plot_data]}]
        if sec_plot_data:
            sec_name = (sec_val_col or 'Secondary Metric').replace('_', ' ').title()
            series.append({'name': sec_name, 'data': [p['y'] for p in sec_plot_data]})
        return JsonResponse({'chart_type': 'bar', 'series': series, 'categories': categories, 'kpi': kpi_stats})

    elif chart_type == 'donut_chart':
        counts = {}
        target_col = val_col or (columns[3] if len(columns) > 3 else columns[0])
        for r in parsed_records:
            cat = str(r['raw_row'].get(target_col, 'Unknown'))
            counts[cat] = counts.get(cat, 0) + 1
        labels = list(counts.keys())
        series = list(counts.values())
        return JsonResponse({'chart_type': 'donut', 'labels': labels, 'series': series, 'kpi': kpi_stats})

    elif chart_type == 'kpi_card':
        return JsonResponse({'chart_type': 'kpi', 'kpi': kpi_stats})

    else:
        # Table preview with formatted values
        preview_rows = []
        for r in parsed_records[:20]:
            row_dict = dict(r['raw_row'])
            for k, v in row_dict.items():
                if isinstance(v, (datetime.datetime, datetime.date)):
                    row_dict[k] = v.strftime('%Y-%m-%d %H:%M:%S')
            preview_rows.append(row_dict)
        return JsonResponse({'chart_type': 'table', 'columns': columns, 'rows': preview_rows, 'kpi': kpi_stats})


@login_required
@require_POST
def toggle_table_favorite_api(request, table_id):
    """
    Toggles the is_favorite state of a table metadata record.
    Returns JSON status and new is_favorite value.
    """
    tbl = get_object_or_404(IngestedTableMetadata, id=table_id, user=request.user)
    tbl.is_favorite = not tbl.is_favorite
    tbl.save(update_fields=['is_favorite'])
    return JsonResponse({
        'status': 'success',
        'table_id': tbl.id,
        'is_favorite': tbl.is_favorite,
        'message': f"{'Added to' if tbl.is_favorite else 'Removed from'} favorites"
    })


@login_required
def data_explorer_view(request):
    """
    Full data explorer with table selection, favorites category, schema inspector, and inline cell editing.
    """
    all_tables = IngestedTableMetadata.objects.filter(user=request.user)
    selected_table_id = request.GET.get('table_id')

    favorite_tables = [t for t in all_tables if t.is_favorite]
    active_tables = [t for t in all_tables if not t.is_favorite and t.row_count > 0]
    empty_tables = [t for t in all_tables if not t.is_favorite and t.row_count == 0]

    selected_table = None
    if selected_table_id:
        selected_table = all_tables.filter(id=selected_table_id).first()
    elif favorite_tables:
        selected_table = favorite_tables[0]
    elif active_tables:
        selected_table = active_tables[0]
    elif all_tables.exists():
        selected_table = all_tables.first()

    context = {
        'all_tables': all_tables,
        'favorite_tables': favorite_tables,
        'active_tables': active_tables,
        'empty_tables': empty_tables,
        'selected_table': selected_table,
    }
    return render(request, 'dashboard/data_explorer.html', context)


@login_required
def table_rows_partial(request, table_id):
    """
    HTMX partial for paginated table rows with multi-column filtering, sorting, and search.
    """
    meta = get_object_or_404(IngestedTableMetadata, id=table_id, user=request.user)
    pg_table = meta.pg_table_name
    query = request.GET.get('q', '').strip()
    filter_col = request.GET.get('filter_col', '').strip()
    filter_val = request.GET.get('filter_val', '').strip()
    sort_col = request.GET.get('sort_col', '__hc_id').strip()
    sort_dir = request.GET.get('sort_dir', 'DESC').upper()
    if sort_dir not in ('ASC', 'DESC'):
        sort_dir = 'DESC'

    try:
        per_page = int(request.GET.get('per_page', 25))
    except (ValueError, TypeError):
        per_page = 25
    if per_page not in (15, 25, 50, 100):
        per_page = 25

    try:
        page_num = int(request.GET.get('page', 1))
    except (ValueError, TypeError):
        page_num = 1

    # Validate sort column
    valid_cols_dict = {c['clean_name']: c for c in (meta.columns_schema or [])}
    allowed_sort_cols = set(valid_cols_dict.keys()) | {'__hc_id', '__imported_at'}
    if sort_col not in allowed_sort_cols:
        sort_col = '__hc_id'

    with connection.cursor() as cursor:
        cursor.execute(f'SELECT * FROM "{pg_table}" WHERE "__user_id" = %s ORDER BY "{sort_col}" {sort_dir}', [request.user.id])
        columns = [col[0] for col in cursor.description]
        raw_rows = cursor.fetchall()

    # Convert to dictionaries & apply column filtering + global search
    rows_list = []
    for r in raw_rows:
        row_dict = dict(zip(columns, r))
        
        # 1. Specific Column Filter
        if filter_col and filter_val and filter_col in row_dict:
            val_str = str(row_dict.get(filter_col) or '')
            if filter_val.lower() not in val_str.lower():
                continue

        # 2. Global Search
        if query:
            match = any(query.lower() in str(val).lower() for val in row_dict.values())
            if not match:
                continue

        # Format datetimes in rows for display
        for k, v in row_dict.items():
            if isinstance(v, (datetime.datetime, datetime.date)):
                row_dict[k] = v.strftime('%Y-%m-%d %H:%M:%S')

        rows_list.append(row_dict)

    paginator = Paginator(rows_list, per_page)
    page_obj = paginator.get_page(page_num)

    # Filter out internal columns from visible UI headers
    display_columns = [c for c in columns if c not in ('__user_id',)]

    return render(request, 'dashboard/partials/table_rows.html', {
        'table_meta': meta,
        'page_obj': page_obj,
        'columns': display_columns,
        'query': query,
        'filter_col': filter_col,
        'filter_val': filter_val,
        'sort_col': sort_col,
        'sort_dir': sort_dir,
        'per_page': per_page,
        'total_filtered_rows': len(rows_list),
        'total_table_rows': len(raw_rows),
    })


@login_required
@require_POST
def inline_update_cell_api(request, table_id):
    """
    HTMX inline cell editing endpoint.
    Receives row_id (__hc_id), column_name, and new_value.
    Updates table record safely and returns the updated cell partial.
    """
    meta = get_object_or_404(IngestedTableMetadata, id=table_id, user=request.user)
    pg_table = meta.pg_table_name

    row_id = request.POST.get('row_id')
    column_name = request.POST.get('column_name')
    new_value = request.POST.get('new_value', '')

    if not row_id or not column_name:
        return HttpResponseBadRequest("Missing row_id or column_name.")

    # Validate that column exists in table schema and is not internal
    valid_cols = [c['clean_name'] for c in meta.columns_schema]
    if column_name not in valid_cols:
        return HttpResponseBadRequest("Invalid column name.")

    # Find column type
    col_type = next((c['pg_type'] for c in meta.columns_schema if c['clean_name'] == column_name), 'TEXT')

    # Convert value if needed
    typed_value = new_value
    if col_type in ('BIGINT', 'INTEGER'):
        try:
            typed_value = int(new_value) if new_value.strip() else None
        except ValueError:
            return HttpResponse('<span class="text-rose-400 text-xs">Invalid Integer</span>', status=400)
    elif col_type in ('DOUBLE PRECISION', 'NUMERIC'):
        try:
            typed_value = float(new_value) if new_value.strip() else None
        except ValueError:
            return HttpResponse('<span class="text-rose-400 text-xs">Invalid Float</span>', status=400)

    # Perform update
    with connection.cursor() as cursor:
        update_sql = f'UPDATE "{pg_table}" SET "{column_name}" = %s WHERE "__hc_id" = %s AND "__user_id" = %s'
        cursor.execute(update_sql, [typed_value, row_id, request.user.id])

    response = render(request, 'dashboard/partials/cell_display.html', {
        'table_meta': meta,
        'row_id': row_id,
        'column_name': column_name,
        'value': typed_value,
        'just_updated': True,
    })
    
    # Trigger HTMX toast event
    response['HX-Trigger'] = json.dumps({
        'showToast': {'message': f'Updated {column_name} to "{typed_value}"', 'type': 'success'}
    })
    return response


@login_required
@require_GET
def inline_edit_form_partial(request, table_id):
    """
    HTMX partial to swap cell into input form on click.
    """
    meta = get_object_or_404(IngestedTableMetadata, id=table_id, user=request.user)
    row_id = request.GET.get('row_id')
    column_name = request.GET.get('column_name')
    current_value = request.GET.get('value', '')

    return render(request, 'dashboard/partials/cell_edit.html', {
        'table_meta': meta,
        'row_id': row_id,
        'column_name': column_name,
        'value': current_value,
    })
