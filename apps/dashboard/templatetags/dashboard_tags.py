import datetime
import dateutil.parser as date_parser
from django import template

register = template.Library()

@register.filter
def dict_get(d, key):
    if isinstance(d, dict):
        return d.get(key)
    return getattr(d, key, None)


@register.filter
def format_cell_display(val, col_name=''):
    """
    Renders timestamps, epochs (seconds/ms/us/ns), and ISO strings into human-readable Date & Time (UI display only).
    Preserves all other values as-is.
    """
    if val is None or val == '':
        return '-'
    
    # If already a datetime or date object
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.strftime('%Y-%m-%d %H:%M:%S')

    val_str = str(val).strip()
    col_lower = str(col_name).lower() if col_name else ''
    is_time_col = any(k in col_lower for k in ('time', 'date', 'created', 'updated', '_at', 'timestamp', 'epoch', 'start', 'end', 'instant', 'recorded'))

    # Check for numeric epoch values
    clean_num_str = val_str.replace('.', '', 1)
    if clean_num_str.isdigit() and len(val_str.split('.')[0]) >= 9:
        try:
            num = float(val_str)
            # Nanoseconds (> 1e17)
            if num > 1e17:
                dt = datetime.datetime.fromtimestamp(num / 1e9, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            # Microseconds (> 1e14)
            elif num > 1e14:
                dt = datetime.datetime.fromtimestamp(num / 1e6, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            # Milliseconds (> 1e11)
            elif num > 1e11:
                dt = datetime.datetime.fromtimestamp(num / 1000.0, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
            # Seconds (1e9 to 3e9, e.g. 2001 to 2065)
            elif 1e9 <= num <= 3e9 and (is_time_col or len(val_str.split('.')[0]) == 10):
                dt = datetime.datetime.fromtimestamp(num, tz=datetime.timezone.utc)
                return dt.strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            pass

    # Check for ISO or text datetime strings if column is a time column or string has date-time characters
    if is_time_col or ('T' in val_str and '-' in val_str) or ('-' in val_str and ':' in val_str):
        try:
            dt = date_parser.parse(val_str)
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            pass

    return val_str

