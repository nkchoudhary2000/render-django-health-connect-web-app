from django.db import models
from django.conf import settings

class IngestionBatch(models.Model):
    STATUS_PENDING = 'PENDING'
    STATUS_PROCESSING = 'PROCESSING'
    STATUS_COMPLETED = 'COMPLETED'
    STATUS_FAILED = 'FAILED'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_FAILED, 'Failed'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ingestion_batches')
    filename = models.CharField(max_length=255)
    file_size = models.BigIntegerField(default=0)
    table_count = models.IntegerField(default=0)
    row_count = models.IntegerField(default=0)
    tables_completed = models.IntegerField(default=0)
    rows_migrated = models.IntegerField(default=0)
    progress_percent = models.IntegerField(default=0)
    current_table = models.CharField(max_length=150, blank=True, default='')
    status_message = models.CharField(max_length=255, blank=True, default='Initializing migration...')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    duration_seconds = models.FloatField(default=0.0)
    log = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.filename} ({self.status}) - {self.user.email}"


class IngestedTableMetadata(models.Model):
    CATEGORY_HEART_RATE = 'HEART_RATE'
    CATEGORY_STEPS = 'STEPS'
    CATEGORY_CALORIES = 'CALORIES'
    CATEGORY_SLEEP = 'SLEEP'
    CATEGORY_BLOOD_PRESSURE = 'BLOOD_PRESSURE'
    CATEGORY_OXYGEN = 'OXYGEN_SATURATION'
    CATEGORY_WEIGHT = 'WEIGHT'
    CATEGORY_EXERCISE = 'EXERCISE'
    CATEGORY_GENERIC = 'GENERIC'

    CATEGORY_CHOICES = [
        (CATEGORY_HEART_RATE, 'Heart Rate & Cardio'),
        (CATEGORY_STEPS, 'Steps & Mobility'),
        (CATEGORY_CALORIES, 'Active Energy & Calories'),
        (CATEGORY_SLEEP, 'Sleep Sessions & Stages'),
        (CATEGORY_BLOOD_PRESSURE, 'Blood Pressure'),
        (CATEGORY_OXYGEN, 'Oxygen Saturation (SpO2)'),
        (CATEGORY_WEIGHT, 'Body Weight & Vitals'),
        (CATEGORY_EXERCISE, 'Exercise & Workouts'),
        (CATEGORY_GENERIC, 'Generic Health Metric'),
    ]

    CHART_SPLINE_AREA = 'spline_area'
    CHART_BAR = 'bar_chart'
    CHART_DONUT = 'donut_chart'
    CHART_KPI = 'kpi_card'
    CHART_TABLE = 'table_view'

    CHART_CHOICES = [
        (CHART_SPLINE_AREA, 'Spline / Area (Time Series)'),
        (CHART_BAR, 'Bar / Column (Aggregates)'),
        (CHART_DONUT, 'Donut / Radial (Categories)'),
        (CHART_KPI, 'KPI Summary Card'),
        (CHART_TABLE, 'Data Table Grid'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ingested_tables')
    batch = models.ForeignKey(IngestionBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name='tables')
    source_table_name = models.CharField(max_length=150)
    pg_table_name = models.CharField(max_length=150)
    display_title = models.CharField(max_length=200, blank=True)
    row_count = models.IntegerField(default=0)
    columns_schema = models.JSONField(default=list)
    detected_category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default=CATEGORY_GENERIC)
    recommended_chart = models.CharField(max_length=50, choices=CHART_CHOICES, default=CHART_SPLINE_AREA)
    time_column = models.CharField(max_length=100, blank=True, null=True)
    value_column = models.CharField(max_length=100, blank=True, null=True)
    secondary_value_column = models.CharField(max_length=100, blank=True, null=True)
    stats_cache = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_favorite = models.BooleanField(default=False)
    is_synced_to_neon = models.BooleanField(default=False)
    neon_row_count = models.IntegerField(default=0)
    neon_synced_at = models.DateTimeField(null=True, blank=True)
    last_synced_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'source_table_name')
        ordering = ['source_table_name']

    def __str__(self):
        return f"{self.display_title or self.source_table_name} ({self.row_count} rows)"
