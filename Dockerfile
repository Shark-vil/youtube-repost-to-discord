FROM python:3.12-slim
WORKDIR /app
COPY app.py /app/app.py
RUN mkdir /data && chown nobody:nogroup /data
USER nobody
ENV STATE_PATH=/data/state.json PYTHONUNBUFFERED=1
CMD ["python", "app.py"]
