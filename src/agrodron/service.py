
from datetime import timedelta

from agrodron.db import connect
from psycopg.types.json import Jsonb


def priority_for(severity: str, confidence: float) -> str:
    if severity == "critical":
        return "critical"
    if severity == "high" and confidence >= 0.80:
        return "high"
    if severity in ("medium", "high") or confidence >= 0.60:
        return "medium"
    return "low"


def create_observation(data):
    priority = priority_for(data.severity, data.confidence)
    due_hours = {
        "critical": 4,
        "high": 24,
        "medium": 72,
        "low": 168,
    }[priority]

    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM flights WHERE id=%s",
                (data.flight_id,)
            )

            if not cur.fetchone():
                return None

            cur.execute(
                """
                INSERT INTO observations
                (flight_id, issue_type, severity, confidence, location,
                 description, image_uri, source_payload)
                VALUES (
                    %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                    %s, %s, %s
                )
                RETURNING id
                """,
                (
                    data.flight_id,
                    data.issue_type,
                    data.severity,
                    data.confidence,
                    data.longitude,
                    data.latitude,
                    data.description,
                    data.image_uri,
                    Jsonb(data.source_payload),
                )
            )

            observation_id = cur.fetchone()["id"]

            cur.execute(
                """
                INSERT INTO tasks (observation_id, title, priority, due_at)
                VALUES (%s, %s, %s, now() + (%s * interval '1 hour'))
                RETURNING id
                """,
                (
                    observation_id,
                    f"Проверить: {data.issue_type}",
                    priority,
                    due_hours,
                )
            )

            task_id = cur.fetchone()["id"]

            cur.execute(
                """
                INSERT INTO task_events
                (task_id, old_status, new_status, comment)
                VALUES (%s, NULL, 'open',
                        'Создано автоматически по наблюдению')
                """,
                (task_id,)
            )

        conn.commit()

    return {
        "observation_id": observation_id,
        "task_id": task_id,
        "priority": priority,
    }


def list_tasks(status=None):
    with connect() as conn, conn.cursor() as cur:
        if status:
            cur.execute(
                "SELECT * FROM tasks WHERE status=%s ORDER BY due_at",
                (status,)
            )
        else:
            cur.execute("SELECT * FROM tasks ORDER BY due_at")

        return cur.fetchall()
