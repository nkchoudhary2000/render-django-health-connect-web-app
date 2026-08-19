import re
from typing import Dict, List, Any

HEALTH_METRIC_PATTERNS = [
    {
        'category': 'HEART_RATE',
        'title': 'Heart Rate & Pulse',
        'chart': 'spline_area',
        'table_regex': r'(heart_rate|pulse|bpm|hr_record|cardio|hrv)',
        'value_regex': r'(bpm|beats_per_minute|heart_rate|pulse|rate|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|record_time|date)',
    },
    {
        'category': 'STEPS',
        'title': 'Daily Step Count & Cadence',
        'chart': 'bar_chart',
        'table_regex': r'(step|steps|step_count|steps_record|pedometer)',
        'value_regex': r'(count|steps|step_count|total_steps|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|record_date|date)',
    },
    {
        'category': 'CALORIES',
        'title': 'Active Calories Burned',
        'chart': 'bar_chart',
        'table_regex': r'(calorie|calories|active_calories|energy|energy_expended|burn)',
        'value_regex': r'(calories|energy|kcal|active_calories|total_calories|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    },
    {
        'category': 'SLEEP',
        'title': 'Sleep Stages & Duration',
        'chart': 'donut_chart',
        'table_regex': r'(sleep|sleep_stage|sleep_session|sleep_record|nap)',
        'value_regex': r'(stage|stage_type|sleep_stage|duration_minutes|duration|state)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    },
    {
        'category': 'BLOOD_PRESSURE',
        'title': 'Blood Pressure (Systolic / Diastolic)',
        'chart': 'spline_area',
        'table_regex': r'(blood_pressure|bp_record|hypertension)',
        'value_regex': r'(systolic|systolic_mmhg|sys|upper)',
        'secondary_value_regex': r'(diastolic|diastolic_mmhg|dia|lower)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    },
    {
        'category': 'OXYGEN_SATURATION',
        'title': 'Blood Oxygen (SpO2)',
        'chart': 'spline_area',
        'table_regex': r'(oxygen|spo2|oxygen_saturation|oximetry)',
        'value_regex': r'(percentage|spo2|saturation|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    },
    {
        'category': 'WEIGHT',
        'title': 'Body Weight & Composition',
        'chart': 'spline_area',
        'table_regex': r'(weight|body_weight|body_mass|weight_record|bmi)',
        'value_regex': r'(weight|kg|mass|weight_kg|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    },
    {
        'category': 'EXERCISE',
        'title': 'Workout & Exercise Sessions',
        'chart': 'bar_chart',
        'table_regex': r'(exercise|workout|activity|session|running|cycling)',
        'value_regex': r'(duration|distance|calories|speed|power|value)',
        'time_regex': r'(start_time|timestamp|time|date_time|date)',
    }
]

class HealthSchemaAnalyzer:
    def analyze_table(self, table_name: str, columns: List[Dict[str, Any]], samples: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Analyzes table name and columns to detect health metrics, suitable chart type,
        timestamp column, and value columns.
        """
        lower_tbl = table_name.lower()
        col_names = [c['clean_name'].lower() for c in columns]
        
        # 1. Match against known health patterns
        for pat in HEALTH_METRIC_PATTERNS:
            tbl_match = bool(re.search(pat['table_regex'], lower_tbl))
            
            # Check if value regex matches any column
            val_col = None
            for c in columns:
                clean_c = c['clean_name'].lower()
                if re.search(pat['value_regex'], clean_c):
                    val_col = c['clean_name']
                    break

            # Check time regex
            time_col = None
            for c in columns:
                clean_c = c['clean_name'].lower()
                if re.search(pat['time_regex'], clean_c):
                    time_col = c['clean_name']
                    break

            # Secondary value column if applicable (e.g. diastolic in BP)
            sec_val_col = None
            if 'secondary_value_regex' in pat:
                for c in columns:
                    clean_c = c['clean_name'].lower()
                    if re.search(pat['secondary_value_regex'], clean_c):
                        sec_val_col = c['clean_name']
                        break

            if tbl_match or (val_col and time_col):
                # Generate clean human-readable title
                clean_title = pat['title']
                if not tbl_match:
                    clean_title = table_name.replace('_', ' ').title()

                return {
                    'category': pat['category'],
                    'display_title': clean_title,
                    'recommended_chart': pat['chart'],
                    'time_column': time_col or self._find_fallback_time_col(columns),
                    'value_column': val_col or self._find_fallback_numeric_col(columns),
                    'secondary_value_column': sec_val_col,
                    'stats_summary': self._compute_preview_stats(samples, val_col),
                }

        # 2. Fallback heuristic
        fallback_time = self._find_fallback_time_col(columns)
        fallback_numeric = self._find_fallback_numeric_col(columns)

        if fallback_time and fallback_numeric:
            recommended_chart = 'spline_area'
        elif fallback_numeric:
            recommended_chart = 'bar_chart'
        else:
            recommended_chart = 'table_view'

        return {
            'category': 'GENERIC',
            'display_title': table_name.replace('_', ' ').title(),
            'recommended_chart': recommended_chart,
            'time_column': fallback_time,
            'value_column': fallback_numeric,
            'secondary_value_column': None,
            'stats_summary': self._compute_preview_stats(samples, fallback_numeric),
        }

    def _find_fallback_time_col(self, columns: List[Dict[str, Any]]) -> str:
        for c in columns:
            clean = c['clean_name'].lower()
            if any(t in clean for t in ['time', 'date', 'created', 'stamp', 'epoch']):
                return c['clean_name']
        return None

    def _find_fallback_numeric_col(self, columns: List[Dict[str, Any]]) -> str:
        for c in columns:
            clean = c['clean_name'].lower()
            if clean in ('__hc_id', '__user_id', 'id', 'user_id', 'client_record_id'):
                continue
            if c.get('pg_type') in ('BIGINT', 'INTEGER', 'DOUBLE PRECISION', 'NUMERIC'):
                return c['clean_name']
        return None

    def _compute_preview_stats(self, samples: List[Dict[str, Any]], value_col: str) -> Dict[str, Any]:
        if not samples or not value_col:
            return {}
        
        nums = []
        for s in samples:
            val = s.get(value_col)
            if isinstance(val, (int, float)):
                nums.append(val)

        if not nums:
            return {}

        return {
            'sample_count': len(nums),
            'min': min(nums),
            'max': max(nums),
            'avg': round(sum(nums) / len(nums), 2),
            'latest': nums[-1],
        }
