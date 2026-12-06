from fastapi import FastAPI, HTTPException
from agrodron.db import connect
from agrodron.schemas import ObservationIn, TaskUpdate
from agrodron.service import create_observation, list_tasks

app = FastAPI(title="AgroDrone DB API", version="1.0.0",
              description="Учёт полётов агродронов, обнаружений и заданий агроному.")

@app.get("/health")
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        raise HTTPException(503, detail=f"database unavailable: {exc}")

@app.get("/fields")
def fields():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id,farm_id,name,area_ha,crop FROM fields ORDER BY id")
        return cur.fetchall()

@app.get("/drones")
def drones():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id,serial_number,model,status FROM drones ORDER BY id")
        return cur.fetchall()

@app.get("/flights")
def flights(field_id: int | None = None):
    with connect() as conn, conn.cursor() as cur:
        if field_id:
            cur.execute("SELECT * FROM flights WHERE field_id=%s ORDER BY started_at DESC", (field_id,))
        else:
            cur.execute("SELECT * FROM flights ORDER BY started_at DESC")
        return cur.fetchall()

@app.post("/observations", status_code=201)
def observations(payload: ObservationIn):
    result = create_observation(payload)
    if result is None:
        raise HTTPException(404, detail="flight_id not found")
    return result

@app.get("/observations")
def get_observations():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM v_observation_trace ORDER BY observation_id DESC")
        return cur.fetchall()

@app.get("/tasks")
def tasks(status: str | None = None):
    return list_tasks(status)

@app.patch("/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, detail="no fields supplied")
    allowed = {"status", "agronomist_id", "resolution_note"}
    if set(changes) - allowed:
        raise HTTPException(400, detail="unsupported fields")
    assignments = ", ".join(f"{key}=%s" for key in changes)
    values = list(changes.values()) + [task_id]
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"UPDATE tasks SET {assignments} WHERE id=%s RETURNING *", values)
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, detail="task not found")
        conn.commit()
        return row

@app.get("/tasks/{task_id}/history")
def task_history(task_id: int):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM task_events WHERE task_id=%s ORDER BY changed_at", (task_id,))
        return cur.fetchall()
