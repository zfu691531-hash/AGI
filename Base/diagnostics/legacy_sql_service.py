"""历史 SQL 诊断服务；不属于 Sophie 的正式启动路径。"""

from __future__ import annotations

from fastapi import Body, FastAPI

from Base.Client.mysqlClient import MySQLClient
from Base.Config.logConfig import setup_logging


setup_logging()
app = FastAPI()


@app.post("/execute_sql")
def read_root(sql: str = Body(..., embed=True)):
    return MySQLClient().execute_sync(sql)
