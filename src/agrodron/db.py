import os
import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://agro:agro_demo_password@localhost:5432/agrodron")

def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)
