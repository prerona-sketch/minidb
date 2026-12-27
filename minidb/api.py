import os, threading
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .engine import Database

class Query(BaseModel):
    sql: str

def create_app(path=None):
    app = FastAPI(title="MiniDB")
    db = Database(path or os.getenv("MINIDB_PATH", "data.db"))
    lock = threading.Lock()

    @app.post("/query")
    def query(q: Query):
        with lock:
            try:
                return db.execute(q.sql)
            except (ValueError, TypeError) as e:
                raise HTTPException(400, str(e))

    @app.get("/tables")
    def tables():
        with lock:
            return db.tables()

    return app
