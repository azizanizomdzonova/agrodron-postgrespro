-- 1. Проблемы по полям и типам
SELECT fld.name AS field, o.issue_type, COUNT(*) AS issue_count
FROM observations o
JOIN flights f ON f.id=o.flight_id
JOIN fields fld ON fld.id=f.field_id
GROUP BY fld.name, o.issue_type
ORDER BY issue_count DESC;

-- 2. Очередь заданий: сначала критические и просроченные
SELECT t.id, t.title, t.priority, t.status, t.due_at,
       fld.name AS field, o.issue_type,
       ST_Y(o.location) AS latitude, ST_X(o.location) AS longitude
FROM tasks t
JOIN observations o ON o.id=t.observation_id
JOIN flights f ON f.id=o.flight_id
JOIN fields fld ON fld.id=f.field_id
WHERE t.status IN ('open','in_progress')
ORDER BY CASE t.priority
  WHEN 'critical' THEN 1 WHEN 'high' THEN 2
  WHEN 'medium' THEN 3 ELSE 4 END, t.due_at;

-- 3. Нагрузка парка дронов
SELECT d.serial_number, COUNT(f.id) AS flights_count,
       COALESCE(SUM(EXTRACT(EPOCH FROM (f.ended_at-f.started_at))/60),0)::numeric(10,1) AS flight_minutes
FROM drones d LEFT JOIN flights f ON f.drone_id=d.id
GROUP BY d.id ORDER BY flights_count DESC;

-- 4. Просроченные задания
SELECT id, title, priority, due_at
FROM tasks
WHERE status IN ('open','in_progress') AND due_at < now()
ORDER BY due_at;

-- 5. Доля закрытых заданий
SELECT COUNT(*) FILTER (WHERE status='done') AS done,
       COUNT(*) AS total,
       ROUND(100.0 * COUNT(*) FILTER (WHERE status='done') / NULLIF(COUNT(*),0), 1) AS done_percent
FROM tasks;
