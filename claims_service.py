# -*- coding: utf-8 -*-
"""Точка входа claims-контура: uvicorn claims_service:app.

База по умолчанию: claims.sqlite3 в текущей папке; переопределяется
переменной окружения CLAIMS_DB_PATH.
"""

from insurance_core.claims_api import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
