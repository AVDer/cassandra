# Build from the repo root: docker compose build mom-mcp
FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY models/ models/
COPY manager/ manager/
COPY vector_mcp/ vector_mcp/

ENV MCP_HOST=0.0.0.0 MCP_PORT=8001 PYTHONUNBUFFERED=1
EXPOSE 8001
CMD ["python", "-m", "vector_mcp.server"]
