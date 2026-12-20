import sqlite3
import glob
import os
from pathlib import Path

db_path = Path(__file__).resolve().parent.parent.parent / "storage" / "viralreel.db"
conn = sqlite3.connect(str(db_path))
cursor = conn.cursor()

# Find jobs for LMbea5SozeM or GTA stream
cursor.execute("SELECT id FROM jobs WHERE payload_json LIKE '%LMbea5SozeM%' OR source_title LIKE '%Mythpat%'")
job_ids = [r[0] for r in cursor.fetchall()]
print("Found jobs to purge:", job_ids)

storage_dir = db_path.parent
for j_id in job_ids:
    cursor.execute("DELETE FROM clips WHERE job_id = ?", (j_id,))
    cursor.execute("DELETE FROM jobs WHERE id = ?", (j_id,))
    for sub in ["downloads", "clips", "subtitles", "exports", "logs"]:
        pattern = str(storage_dir / sub / f"{j_id}*")
        for f in glob.glob(pattern):
            try:
                os.remove(f)
                print("Deleted:", f)
            except Exception as e:
                print("Err removing:", f, e)

conn.commit()
print("Cache purge complete.")
