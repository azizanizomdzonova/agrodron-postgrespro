from agrodron.db import connect

def seed():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM farms")
        if cur.fetchone()["n"]:
            return
        cur.execute("INSERT INTO farms(name,region) VALUES ('Учебное хозяйство','Московская область') RETURNING id")
        farm = cur.fetchone()["id"]
        cur.execute("""INSERT INTO fields(farm_id,name,area_ha,crop,boundary)
          VALUES (%s,'Поле Северное',42.5,'Пшеница',
          ST_Multi(ST_GeomFromText('POLYGON((37.60 55.75,37.62 55.75,37.62 55.76,37.60 55.76,37.60 55.75))',4326)))
          RETURNING id""", (farm,))
        field = cur.fetchone()["id"]
        cur.execute("INSERT INTO drones(serial_number,model,max_flight_minutes) VALUES ('AGRO-001','AgroScan X4',35) RETURNING id")
        drone = cur.fetchone()["id"]
        cur.execute("INSERT INTO agronomists(full_name) VALUES ('Иванов Иван Иванович')")
        cur.execute("""INSERT INTO flights(field_id,drone_id,pilot_name,started_at,ended_at,route,telemetry)
          VALUES (%s,%s,'Оператор демонстрации',now()-interval '2 hours',now()-interval '1 hour',
          ST_GeomFromText('LINESTRING(37.605 55.752,37.615 55.758)',4326),
          '{"altitude_m":80,"speed_m_s":6,"camera":"multispectral"}'::jsonb)""", (field,drone))
        conn.commit()

if __name__ == "__main__":
    seed()
