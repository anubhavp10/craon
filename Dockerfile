FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py agent.py vision.py storage.py spool_mcp.py fixture.py test_app.py ./
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","8000"]
