FROM python:3.12.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN --mount=type=bind,target=/context test ! -e /context/.env && test ! -e /context/.env.compose
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY alembic.ini .
COPY migrations/ migrations/
COPY app/ app/
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["python", "-m", "app.container"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
