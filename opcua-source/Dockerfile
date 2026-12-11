FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    useradd --uid 10001 --create-home lab && mkdir /data && chown lab:lab /data
COPY opcua_lab/ ./opcua_lab/
USER lab
CMD ["python", "-m", "opcua_lab.collector"]
