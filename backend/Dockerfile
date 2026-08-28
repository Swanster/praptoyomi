FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml ./
RUN uv pip install --system --no-cache .
COPY app ./app
COPY run.sh ./
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["./run.sh"]
