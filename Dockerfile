FROM python:3.12-slim

WORKDIR /app
COPY . /app

EXPOSE 19001 19002 19003 19004 19005 18888

CMD ["python", "aetherweave_mcp.py"]
