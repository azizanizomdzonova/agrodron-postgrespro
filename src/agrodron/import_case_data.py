"""Import the four official AgroDataBase case CSV files into AgroDrone DB.

Expected directory layout (extract agrodrone-data.zip into data/source):
    data/source/data/01_оперативные_рапорты.csv
    data/source/data/02_результаты_дешифровки.csv
    data/source/data/03_полевые_поручения.csv
    data/source/data/04_акты_наземных_обходов.csv

The import is repeatable: source identifiers and natural keys are upserted.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, time, timezone
from pathlib import Path

from psycopg.types.json import Jsonb

from agrodron.db import connect

FILES = {
    "flights": "01_оперативные_рапорты.csv",
    "observations": "02_результаты_дешифровки.csv",
    "tasks": "03_полевые_поручения.csv",
    "inspections": "04_акты_наземных_обходов.csv",
}
NO_VALUE = {"", "—", "-", "нет данных"}


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return None if value in NO_VALUE else value


def read_csv(source_dir: Path, filename: str) -> list[dict[str, str]]:
    candidates = [source_dir / "data" / filename, source_dir / filename]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        raise FileNotFoundError(
            f"Не найден {filename}. Распакуйте архив организаторов в data/source/"
        )
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def as_utc(value: str | None) -> datetime | None:
    value = clean(value)
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def as_date(value: str | None) -> date | None:
    value = clean(value)
    return date.fromisoformat(value) if value else None


def as_float(value: str | None) -> float | None:
    value = clean(value)
    return float(value) if value else None


def urgency_to_priority(value: str) -> str:
    return "high" if value == "высокий" else "low"


def task_status(value: str) -> str:
    return {
        "назначено": "open",
        "выполняется": "in_progress",
        "закрыто": "done",
        "отменено": "rejected",
    }[value]


def observation_severity(source_priority: str) -> str:
    # The source provides action priority, not a model severity/confidence score.
    return {
        "срочно": "critical",
        "проверить при обходе": "high",
        "повторить обследование": "medium",
        "не требует действий": "low",
    }[source_priority]


def import_all(source_dir: Path) -> dict[str, int]:
    reports = read_csv(source_dir, FILES["flights"])
    decoded = read_csv(source_dir, FILES["observations"])
    field_tasks = read_csv(source_dir, FILES["tasks"])
    inspections = read_csv(source_dir, FILES["inspections"])

    counts = {"farms": 0, "fields": 0, "drones": 0, "pilots": 0,
              "flights": 0, "images": 0, "observations": 0,
              "tasks": 0, "inspections": 0}

    with connect() as conn, conn.cursor() as cur:
        farm_ids: dict[str, int] = {}
        field_ids: dict[tuple[str, str], int] = {}
        drone_ids: dict[str, int] = {}
        pilot_ids: dict[str, int] = {}
        flight_ids: dict[str, int] = {}
        image_ids: dict[str, int] = {}
        observation_ids: dict[tuple[str, str, str], int] = {}
        agronomist_ids: dict[str, int] = {}

        # Flights are the parent records: create farms, fields, drones, pilots first.
        for row in reports:
            farm_name = row["Подразделение хозяйства"]
            cur.execute(
                "INSERT INTO farms(name, region) VALUES (%s, %s) "
                "ON CONFLICT (name) DO UPDATE SET region=EXCLUDED.region RETURNING id",
                (farm_name, "Регион не указан в первичном рапорте"),
            )
            farm_id = cur.fetchone()["id"]
            farm_ids[farm_name] = farm_id

            field_name = row["Участок по рапорту"]
            cur.execute(
                "INSERT INTO fields(farm_id,name,area_ha,crop) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT (farm_id,name) DO UPDATE SET area_ha=EXCLUDED.area_ha, "
                "crop=EXCLUDED.crop RETURNING id",
                (farm_id, field_name, float(row["Площадь обследуемого поля, га"]), row["Культура на участке"]),
            )
            field_ids[(farm_name, field_name)] = cur.fetchone()["id"]

            drone_label = row["Бортовая маркировка"]
            serial, _, model = drone_label.partition(" / ")
            cur.execute(
                "INSERT INTO drones(serial_number,model) VALUES (%s,%s) "
                "ON CONFLICT (serial_number) DO UPDATE SET model=EXCLUDED.model RETURNING id",
                (serial.strip(), model.strip() or serial.strip()),
            )
            drone_ids[serial.strip()] = cur.fetchone()["id"]

            pilot_name = row["Пилот в журнале"]
            cur.execute(
                "INSERT INTO pilots(full_name) VALUES (%s) ON CONFLICT (full_name) "
                "DO UPDATE SET full_name=EXCLUDED.full_name RETURNING id",
                (pilot_name,),
            )
            pilot_ids[pilot_name] = cur.fetchone()["id"]

            flight_code = row["Код вылета для сопоставления документов"]
            start_at = as_utc(row["Начало по UTC"])
            end_at = as_utc(row["Окончание по UTC"])
            dispatch = row["Итог диспетчеризации"]
            status = "completed" if dispatch == "вылет выполнен" else "aborted"
            cur.execute(
                """INSERT INTO flights
                   (field_id,drone_id,pilot_name,pilot_id,started_at,ended_at,flight_status,
                    source_flight_code,source_report_code,crew_name,mission_code,
                    reported_frame_count,dispatch_result,dispatch_note)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (source_flight_code) WHERE source_flight_code IS NOT NULL
                   DO UPDATE SET field_id=EXCLUDED.field_id, drone_id=EXCLUDED.drone_id,
                     pilot_name=EXCLUDED.pilot_name, pilot_id=EXCLUDED.pilot_id,
                     started_at=EXCLUDED.started_at, ended_at=EXCLUDED.ended_at,
                     flight_status=EXCLUDED.flight_status, source_report_code=EXCLUDED.source_report_code,
                     crew_name=EXCLUDED.crew_name, mission_code=EXCLUDED.mission_code,
                     reported_frame_count=EXCLUDED.reported_frame_count,
                     dispatch_result=EXCLUDED.dispatch_result, dispatch_note=EXCLUDED.dispatch_note
                   RETURNING id""",
                (field_ids[(farm_name, field_name)], drone_ids[serial.strip()], pilot_name,
                 pilot_ids[pilot_name], start_at, end_at, status, flight_code,
                 row["Вахтенный лист"], row["Сменный экипаж"], row["Маршрут в задании"],
                 int(row["Кадров в папке"]), dispatch, clean(row["Заметка дежурного"])),
            )
            flight_ids[flight_code] = cur.fetchone()["id"]
            counts["flights"] += 1

        counts["farms"] = len(farm_ids)
        counts["fields"] = len(field_ids)
        counts["drones"] = len(drone_ids)
        counts["pilots"] = len(pilot_ids)

        # Classification reference values from the interpretation CSV.
        issue_names = sorted({r["Предварительный вывод обработки"] for r in decoded})
        for name in issue_names:
            is_problem = name != "визуальных аномалий не отмечено"
            cur.execute(
                "INSERT INTO issue_types(name,is_problem) VALUES (%s,%s) "
                "ON CONFLICT (name) DO UPDATE SET is_problem=EXCLUDED.is_problem RETURNING id",
                (name, is_problem),
            )

        # One image record per unique path; each frame may contain several analysed fragments.
        for row in decoded:
            path = row["Загруженный файл кадра"]
            flight_code = row["Код вылета по рапорту"]
            cur.execute(
                """INSERT INTO image_records(flight_id,file_path,captured_at,source_folder,image_quality)
                   VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (file_path) DO UPDATE SET flight_id=EXCLUDED.flight_id,
                     captured_at=EXCLUDED.captured_at, source_folder=EXCLUDED.source_folder,
                     image_quality=EXCLUDED.image_quality RETURNING id""",
                (flight_ids[flight_code], path, as_utc(row["Время кадра (UTC)"]),
                 row["Папка материалов из архива"], row["Качество снимка"]),
            )
            image_ids[path] = cur.fetchone()["id"]
            counts["images"] = len(image_ids)

        issue_ids: dict[str, int] = {}
        for name in issue_names:
            cur.execute("SELECT id FROM issue_types WHERE name=%s", (name,))
            issue_ids[name] = cur.fetchone()["id"]

        for row in decoded:
            flight_code = row["Код вылета по рапорту"]
            path = row["Загруженный файл кадра"]
            fragment = row["Участок на изображении"]
            issue_name = row["Предварительный вывод обработки"]
            source_priority = row["Приоритет контрольного действия"]
            severity = observation_severity(source_priority)
            description = (
                f"Вывод дешифровки: {issue_name}. "
                f"Качество снимка: {row['Качество снимка']}. "
                f"Приоритет контрольного действия: {source_priority}."
            )
            cur.execute(
                """INSERT INTO observations
                   (flight_id,issue_type,severity,confidence,location,description,image_uri,
                    source_payload,issue_type_id,image_record_id,fragment_code,ndvi,
                    source_assessment,source_image_quality,source_action_priority,observed_at)
                   VALUES (%s,%s,%s,NULL,NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (image_record_id,fragment_code)
                     WHERE image_record_id IS NOT NULL AND fragment_code IS NOT NULL
                   DO UPDATE SET issue_type=EXCLUDED.issue_type,severity=EXCLUDED.severity,
                     description=EXCLUDED.description,image_uri=EXCLUDED.image_uri,
                     source_payload=EXCLUDED.source_payload,issue_type_id=EXCLUDED.issue_type_id,
                     ndvi=EXCLUDED.ndvi,source_assessment=EXCLUDED.source_assessment,
                     source_image_quality=EXCLUDED.source_image_quality,
                     source_action_priority=EXCLUDED.source_action_priority,
                     observed_at=EXCLUDED.observed_at
                   RETURNING id""",
                (flight_ids[flight_code], issue_name, severity, description, path,
                 Jsonb(row), issue_ids[issue_name], image_ids[path], fragment,
                 as_float(row["NDVI, расчетное значение"]), issue_name,
                 row["Качество снимка"], source_priority, as_utc(row["Время кадра (UTC)"])),
            )
            observation_ids[(flight_code, path, fragment)] = cur.fetchone()["id"]
            counts["observations"] += 1

        for row in field_tasks:
            key = (row["Основание (рейс)"], row["Основание (файл)"], row["Основание (контур кадра)"])
            observation_id = observation_ids[key]
            source_code = row["Номер поручения отдела"]
            created_at = as_utc(row["Зарегистрировано (UTC)"])
            plan_date = as_date(row["Плановая дата"])
            due_at = datetime.combine(plan_date, time(23, 59, 59), tzinfo=timezone.utc)
            closed_date = as_date(row["Дата закрытия"])
            closed_at = datetime.combine(closed_date, time(23, 59, 59), tzinfo=timezone.utc) if closed_date else None
            status = task_status(row["Отметка о ходе"])
            priority = urgency_to_priority(row["Уровень срочности"])
            resolution = clean(row["Итог или причина переноса"])
            cur.execute(
                """INSERT INTO tasks
                   (observation_id,title,priority,status,due_at,created_at,updated_at,
                    source_task_code,created_by_name,action_description,urgency_source,
                    closed_at,source_status,resolution_note)
                   VALUES (%s,%s,%s,%s,%s,%s,COALESCE(%s,%s),%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (source_task_code) WHERE source_task_code IS NOT NULL
                   DO UPDATE SET observation_id=EXCLUDED.observation_id,title=EXCLUDED.title,
                     priority=EXCLUDED.priority,status=EXCLUDED.status,due_at=EXCLUDED.due_at,
                     created_at=EXCLUDED.created_at,updated_at=EXCLUDED.updated_at,
                     created_by_name=EXCLUDED.created_by_name,action_description=EXCLUDED.action_description,
                     urgency_source=EXCLUDED.urgency_source,closed_at=EXCLUDED.closed_at,
                     source_status=EXCLUDED.source_status,resolution_note=EXCLUDED.resolution_note
                   RETURNING id""",
                (
                    observation_id,
                    row["Указание полевому подразделению"],
                    priority,
                    status,
                    due_at,
                    created_at,
                    closed_at,
                    created_at,
                    source_code,
                    row["Кто поставил задачу"],
                    row["Что обнаружено при дешифровке"],
                    row["Уровень срочности"],
                    closed_at,
                    row["Отметка о ходе"],
                    resolution,
                ),
            )
            counts["tasks"] += 1

        for row in inspections:
            agronomist_name = row["Агроном на выезде"]
            cur.execute(
                "INSERT INTO agronomists(full_name) VALUES (%s) ON CONFLICT (full_name) "
                "DO UPDATE SET full_name=EXCLUDED.full_name RETURNING id",
                (agronomist_name,),
            )
            agronomist_ids[agronomist_name] = cur.fetchone()["id"]
            farm_name = row["Отделение / хозяйство"]
            field_name = row["Контур, указанный инспектором"]
            related_code = clean(row["Номер воздушного обследования (если упомянут)"])
            related_flight_id = flight_ids.get(related_code) if related_code else None
            cur.execute(
                """INSERT INTO ground_inspections
                   (source_act_code,field_id,agronomist_id,inspection_date,crop,growth_phase,
                    soil_moisture_pct,external_condition,related_flight_id,recommendation)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (source_act_code) DO UPDATE SET field_id=EXCLUDED.field_id,
                     agronomist_id=EXCLUDED.agronomist_id,inspection_date=EXCLUDED.inspection_date,
                     crop=EXCLUDED.crop,growth_phase=EXCLUDED.growth_phase,
                     soil_moisture_pct=EXCLUDED.soil_moisture_pct,
                     external_condition=EXCLUDED.external_condition,
                     related_flight_id=EXCLUDED.related_flight_id,
                     recommendation=EXCLUDED.recommendation""",
                (row["Акт агрономического обхода"], field_ids[(farm_name, field_name)],
                 agronomist_ids[agronomist_name], as_date(row["Дата выезда"]), row["Культура в акте"],
                 row["Фаза роста, по оценке инспектора"], as_float(row["Влажность верхнего слоя почвы, %"]),
                 row["Внешняя оценка состояния"], related_flight_id,
                 clean(row["Рекомендация по акту"])),
            )
            counts["inspections"] += 1

        conn.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Import official AgroDrone case CSV files")
    parser.add_argument("--source-dir", default="data/source", help="Folder with extracted source CSV files")
    args = parser.parse_args()
    counts = import_all(Path(args.source_dir))
    print("Импорт завершён:")
    for name, count in counts.items():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
