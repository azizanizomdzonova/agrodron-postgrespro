-- Применить один раз к уже созданной базе, если схема была инициализирована
-- до изменения правила времени окончания полёта.
ALTER TABLE flights DROP CONSTRAINT IF EXISTS flights_check;
ALTER TABLE flights DROP CONSTRAINT IF EXISTS flights_time_order_check;

ALTER TABLE flights
    ADD CONSTRAINT flights_time_order_check
    CHECK (ended_at IS NULL OR ended_at > started_at);
