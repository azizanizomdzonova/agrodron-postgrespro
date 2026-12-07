from agrodron.db import connect
from psycopg.types.json import Jsonb


def priority_for(severity: str, confidence: float) -> str:
    """Определяет приоритет задания по тяжести и уверенности модели."""
    if severity == "critical":
        return "critical"
    if severity == "high" and confidence >= 0.80:
        return "high"
    if severity in ("medium", "high") or confidence >= 0.60:
        return "medium"
    return "low"


def create_flight(data):
    """Создаёт полёт после проверки поля, дрона и его технического состояния."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM fields WHERE id = %s", (data.field_id,))
        if cur.fetchone() is None:
            raise LookupError("Указанное поле не найдено")

        cur.execute(
            """
            SELECT id, status, max_flight_minutes
            FROM drones
            WHERE id = %s
            """,
            (data.drone_id,),
        )
        drone = cur.fetchone()
        if drone is None:
            raise LookupError("Указанный дрон не найден")
        if drone["status"] != "ready":
            raise ValueError("Дрон не готов к полёту: проверьте его техническое состояние")

        if data.ended_at is not None and drone["max_flight_minutes"] is not None:
            duration_minutes = (data.ended_at - data.started_at).total_seconds() / 60
            if duration_minutes > drone["max_flight_minutes"]:
                raise ValueError("Превышена максимальная продолжительность полёта для этого дрона")

        cur.execute(
            """
            INSERT INTO flights (
                field_id, drone_id, pilot_name, started_at, ended_at,
                flight_status, telemetry
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, field_id, drone_id, pilot_name, started_at,
                      ended_at, flight_status, telemetry
            """,
            (
                data.field_id,
                data.drone_id,
                data.pilot_name,
                data.started_at,
                data.ended_at,
                data.flight_status,
                Jsonb(data.telemetry),
            ),
        )
        result = cur.fetchone()
        conn.commit()
        return result


def create_observation(data):
    """Сохраняет наблюдение и автоматически создаёт задание агроному."""
    priority = priority_for(data.severity, data.confidence)
    due_hours = {"critical": 4, "high": 24, "medium": 72, "low": 168}[priority]

    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM flights WHERE id=%s", (data.flight_id,))
        if cur.fetchone() is None:
            raise LookupError("Полёт с указанным flight_id не найден")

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
            ),
        )
        observation_id = cur.fetchone()["id"]

        cur.execute(
            """
            INSERT INTO tasks (observation_id, title, priority, due_at)
            VALUES (%s, %s, %s, now() + (%s * interval '1 hour'))
            RETURNING id
            """,
            (observation_id, f"Проверить: {data.issue_type}", priority, due_hours),
        )
        task_id = cur.fetchone()["id"]

        cur.execute(
            """
            INSERT INTO task_events (task_id, old_status, new_status, comment)
            VALUES (%s, NULL, 'open', 'Создано автоматически по наблюдению')
            """,
            (task_id,),
        )
        conn.commit()

    return {"observation_id": observation_id, "task_id": task_id, "priority": priority}


def list_tasks(status=None):
    with connect() as conn, conn.cursor() as cur:
        if status is not None:
            cur.execute("SELECT * FROM tasks WHERE status=%s ORDER BY due_at", (status,))
        else:
            cur.execute("SELECT * FROM tasks ORDER BY due_at")
        return cur.fetchall()


def update_task(task_id: int, changes: dict):
    """Обновляет разрешённые поля задания с проверкой назначаемого агронома."""
    allowed = {"status", "agronomist_id", "resolution_note"}
    if not changes or set(changes) - allowed:
        raise ValueError("Переданы пустые или неподдерживаемые поля")

    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM tasks WHERE id=%s", (task_id,))
        if cur.fetchone() is None:
            raise LookupError("Задание не найдено")

        # NULL снимает назначение; ненулевой ID должен принадлежать активному агроному.
        if "agronomist_id" in changes and changes["agronomist_id"] is not None:
            cur.execute(
                "SELECT id, active FROM agronomists WHERE id=%s",
                (changes["agronomist_id"],),
            )
            agronomist = cur.fetchone()
            if agronomist is None:
                raise LookupError("Агроном не найден")
            if not agronomist["active"]:
                raise ValueError("Нельзя назначить неактивного агронома")

        # Имена колонок берутся только из фиксированного allowlist выше.
        assignments = ", ".join(f"{column}=%s" for column in changes)
        values = list(changes.values()) + [task_id]
        cur.execute(
            f"UPDATE tasks SET {assignments} WHERE id=%s RETURNING *",
            values,
        )
        updated = cur.fetchone()
        conn.commit()
        return updated
