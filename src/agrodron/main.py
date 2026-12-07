from fastapi import FastAPI, HTTPException, Path, Query

from agrodron.db import connect
from agrodron.schemas import FlightCreate, ObservationIn, TaskStatus, TaskUpdate
from agrodron.service import create_flight, create_observation, list_tasks, update_task

app = FastAPI(
    title="AgroDrone DB API",
    version="1.1.0",
    description=(
        "REST API для учёта полётов агродронов, наблюдений и заданий агроному. "
        "Входные данные проверяются Pydantic, бизнес-правила выполняются сервисным слоем."
    ),
)


@app.get("/health", tags=["Служебные"])
def health():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except Exception:
        raise HTTPException(status_code=503, detail="База данных недоступна")


@app.get("/fields", tags=["Справочники"])
def fields():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, farm_id, name, area_ha, crop FROM fields ORDER BY id")
        return cur.fetchall()


@app.get("/drones", tags=["Справочники"])
def drones():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, serial_number, model, status FROM drones ORDER BY id")
        return cur.fetchall()


@app.get("/flights", tags=["Полёты"])
def flights(field_id: int | None = Query(default=None, gt=0)):
    with connect() as conn, conn.cursor() as cur:
        if field_id is not None:
            cur.execute(
                "SELECT * FROM flights WHERE field_id=%s ORDER BY started_at DESC",
                (field_id,),
            )
        else:
            cur.execute("SELECT * FROM flights ORDER BY started_at DESC")
        return cur.fetchall()


@app.post("/flights", status_code=201, tags=["Полёты"])
def add_flight(payload: FlightCreate):
    try:
        return create_flight(payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/observations", status_code=201, tags=["Наблюдения"])
def observations(payload: ObservationIn):
    try:
        return create_observation(payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/observations", tags=["Наблюдения"])
def get_observations():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM v_observation_trace ORDER BY observation_id DESC")
        return cur.fetchall()


@app.get("/tasks", tags=["Задания"])
def tasks(status: TaskStatus | None = Query(default=None)):
    return list_tasks(status)


@app.patch("/tasks/{task_id}", tags=["Задания"])
def patch_task(
    payload: TaskUpdate,
    task_id: int = Path(gt=0),
):
    changes = payload.model_dump(exclude_unset=True)
    try:
        return update_task(task_id, changes)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/tasks/{task_id}/history", tags=["Задания"])
def task_history(task_id: int = Path(gt=0)):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM tasks WHERE id=%s", (task_id,))
        if cur.fetchone() is None:
            raise HTTPException(status_code=404, detail="Задание не найдено")
        cur.execute(
            "SELECT * FROM task_events WHERE task_id=%s ORDER BY changed_at, id",
            (task_id,),
        )
        return cur.fetchall()
