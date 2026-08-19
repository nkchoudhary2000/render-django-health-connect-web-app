import os
import random
import sqlite3
import datetime
from django.conf import settings

def generate_sample_health_db(output_path: str = None) -> str:
    """
    Generates a realistic Health Connect SQLite database with multiple standard tables:
    - heart_rate_record
    - steps_record
    - active_calories_burned_record
    - sleep_stage_record
    - blood_pressure_record
    - oxygen_saturation_record
    """
    if not output_path:
        scratch_dir = os.path.join(settings.BASE_DIR, 'media', 'samples')
        os.makedirs(scratch_dir, exist_ok=True)
        output_path = os.path.join(scratch_dir, f'sample_health_connect_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S")}.db')

    if os.path.exists(output_path):
        os.remove(output_path)

    conn = sqlite3.connect(output_path)
    cur = conn.cursor()

    # 1. Heart Rate Record
    cur.execute("""
        CREATE TABLE heart_rate_record (
            client_record_id TEXT PRIMARY KEY,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            bpm REAL NOT NULL,
            measurement_location TEXT
        );
    """)

    # 2. Steps Record
    cur.execute("""
        CREATE TABLE steps_record (
            client_record_id TEXT PRIMARY KEY,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            count INTEGER NOT NULL
        );
    """)

    # 3. Active Calories Burned Record
    cur.execute("""
        CREATE TABLE active_calories_burned_record (
            client_record_id TEXT PRIMARY KEY,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            energy_kcal REAL NOT NULL
        );
    """)

    # 4. Sleep Stage Record
    cur.execute("""
        CREATE TABLE sleep_stage_record (
            client_record_id TEXT PRIMARY KEY,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            stage TEXT NOT NULL,
            duration_minutes INTEGER NOT NULL
        );
    """)

    # 5. Blood Pressure Record
    cur.execute("""
        CREATE TABLE blood_pressure_record (
            client_record_id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            systolic REAL NOT NULL,
            diastolic REAL NOT NULL,
            body_position TEXT
        );
    """)

    # 6. Oxygen Saturation Record
    cur.execute("""
        CREATE TABLE oxygen_saturation_record (
            client_record_id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            percentage REAL NOT NULL
        );
    """)

    # Populate realistic data over past 7 days
    now = datetime.datetime.now(datetime.timezone.utc)
    
    # Heart Rate (every 30 mins)
    hr_rows = []
    step_rows = []
    cal_rows = []
    bp_rows = []
    spo2_rows = []
    sleep_rows = []

    for d in range(7, 0, -1):
        day_base = now - datetime.timedelta(days=d)
        
        # Steps for the day (hourly chunks)
        daily_total_steps = 0
        for h in range(7, 23):
            t_start = day_base.replace(hour=h, minute=0, second=0)
            t_end = day_base.replace(hour=h, minute=59, second=59)
            steps = random.randint(150, 1800)
            daily_total_steps += steps
            step_rows.append((
                f"step_{d}_{h}",
                t_start.isoformat(),
                t_end.isoformat(),
                steps
            ))

            # Calories
            cal = round(steps * 0.045 + random.uniform(10, 35), 1)
            cal_rows.append((
                f"cal_{d}_{h}",
                t_start.isoformat(),
                t_end.isoformat(),
                cal
            ))

            # Heart rate samples
            bpm = round(random.uniform(62, 125) if 8 <= h <= 20 else random.uniform(55, 75), 1)
            hr_rows.append((
                f"hr_{d}_{h}_1",
                t_start.isoformat(),
                t_end.isoformat(),
                bpm,
                "WRIST"
            ))

        # Sleep stages during night
        sleep_start = day_base.replace(hour=23, minute=0, second=0) - datetime.timedelta(days=1)
        stages = [('AWAKE', 20), ('LIGHT', 120), ('DEEP', 90), ('REM', 80), ('LIGHT', 110), ('DEEP', 60)]
        curr_sleep = sleep_start
        for idx, (stage_name, dur) in enumerate(stages):
            end_s = curr_sleep + datetime.timedelta(minutes=dur)
            sleep_rows.append((
                f"sleep_{d}_{idx}",
                curr_sleep.isoformat(),
                end_s.isoformat(),
                stage_name,
                dur
            ))
            curr_sleep = end_s

        # Blood pressure twice a day
        morning_bp = day_base.replace(hour=8, minute=30, second=0)
        evening_bp = day_base.replace(hour=20, minute=15, second=0)
        bp_rows.append((f"bp_{d}_m", morning_bp.isoformat(), round(random.uniform(115, 128), 1), round(random.uniform(75, 84), 1), "SITTING_ARM"))
        bp_rows.append((f"bp_{d}_e", evening_bp.isoformat(), round(random.uniform(118, 130), 1), round(random.uniform(78, 86), 1), "SITTING_ARM"))

        # SpO2 twice a day
        spo2_rows.append((f"spo2_{d}_m", morning_bp.isoformat(), round(random.uniform(96.5, 99.5), 1)))
        spo2_rows.append((f"spo2_{d}_e", evening_bp.isoformat(), round(random.uniform(97.0, 99.8), 1)))

    cur.executemany("INSERT INTO heart_rate_record VALUES (?, ?, ?, ?, ?)", hr_rows)
    cur.executemany("INSERT INTO steps_record VALUES (?, ?, ?, ?)", step_rows)
    cur.executemany("INSERT INTO active_calories_burned_record VALUES (?, ?, ?, ?)", cal_rows)
    cur.executemany("INSERT INTO sleep_stage_record VALUES (?, ?, ?, ?, ?)", sleep_rows)
    cur.executemany("INSERT INTO blood_pressure_record VALUES (?, ?, ?, ?, ?)", bp_rows)
    cur.executemany("INSERT INTO oxygen_saturation_record VALUES (?, ?, ?)", spo2_rows)

    conn.commit()
    conn.close()

    return output_path
