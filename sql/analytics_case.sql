-- 1. На каких полях обнаружено больше всего ОТКРЫТЫХ проблем?
SELECT f.name AS field, farm.name AS farm,
       COUNT(DISTINCT o.id) AS open_problem_count
FROM tasks t
JOIN observations o ON o.id = t.observation_id
JOIN issue_types it ON it.id = o.issue_type_id AND it.is_problem = TRUE
JOIN flights fl ON fl.id = o.flight_id
JOIN fields f ON f.id = fl.field_id
JOIN farms farm ON farm.id = f.farm_id
WHERE t.status IN ('open', 'in_progress')
GROUP BY f.id, f.name, farm.name
ORDER BY open_problem_count DESC, farm.name, field;

-- 2. Наблюдения со значением NDVI ниже учебного порога 0.40.
-- Порог можно заменить на согласованное с агрономом значение.
SELECT o.id AS observation_id, farm.name AS farm, f.name AS field,
       fl.source_flight_code AS flight_code, ir.file_path, o.fragment_code,
       o.ndvi, it.name AS assessment
FROM observations o
JOIN flights fl ON fl.id = o.flight_id
JOIN fields f ON f.id = fl.field_id
JOIN farms farm ON farm.id = f.farm_id
LEFT JOIN image_records ir ON ir.id = o.image_record_id
LEFT JOIN issue_types it ON it.id = o.issue_type_id
WHERE o.ndvi IS NOT NULL AND o.ndvi < 0.40
ORDER BY o.ndvi ASC;

-- 3. Полёты и снимки, связанные с конкретным проблемным участком.
-- В примере указан П-02; замените название на нужное поле.
SELECT f.name AS field, fl.source_flight_code AS flight_code,
       fl.started_at, fl.ended_at, d.serial_number AS drone,
       p.full_name AS pilot, ir.file_path, ir.captured_at,
       o.fragment_code, o.ndvi, it.name AS assessment
FROM fields f
JOIN flights fl ON fl.field_id = f.id
JOIN drones d ON d.id = fl.drone_id
LEFT JOIN pilots p ON p.id = fl.pilot_id
JOIN observations o ON o.flight_id = fl.id
JOIN issue_types it ON it.id = o.issue_type_id AND it.is_problem = TRUE
LEFT JOIN image_records ir ON ir.id = o.image_record_id
WHERE f.name = 'П-02 / Поле 02, северный контур'
ORDER BY fl.started_at, ir.file_path, o.fragment_code;

-- 4. Незавершённые мероприятия, которые остаются открытыми более 7 дней.
SELECT t.source_task_code, t.title, t.status, t.priority,
       t.created_at, t.due_at, f.name AS field,
       fl.source_flight_code AS flight_code,
       now() - t.created_at AS age
FROM tasks t
JOIN observations o ON o.id = t.observation_id
JOIN flights fl ON fl.id = o.flight_id
JOIN fields f ON f.id = fl.field_id
WHERE t.status IN ('open', 'in_progress')
  AND t.created_at < now() - INTERVAL '7 days'
ORDER BY t.created_at;

-- Дополнительная аналитика: результаты наземных обходов по хозяйствам.
SELECT farm.name AS farm, gi.external_condition,
       COUNT(*) AS inspection_count,
       ROUND(AVG(gi.soil_moisture_pct), 1) AS avg_soil_moisture_pct
FROM ground_inspections gi
JOIN fields f ON f.id = gi.field_id
JOIN farms farm ON farm.id = f.farm_id
GROUP BY farm.name, gi.external_condition
ORDER BY farm.name, inspection_count DESC;
