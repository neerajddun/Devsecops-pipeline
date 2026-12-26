mkdir -p /home/ubuntu/sentinel-api && cd /home/ubuntu/sentinel-api

cat > main.py <<'EOF'
import json, os
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI
from openai import OpenAI

app = FastAPI()

@app.post("/api/builds/{build}/analyze")
def analyze(build: int):
    with psycopg.connect(row_factory=dict_row) as conn:
        rows = conn.execute(
            "SELECT cve, package, installed, fixed, severity "
            "FROM findings WHERE build::text = %s", (str(build),)
        ).fetchall()
    if not rows:
        return {"build": build, "count": 0, "analysis": "No findings stored."}
    reply = OpenAI(timeout=75).chat.completions.create(
        model=os.environ["OPENAI_MODEL"],
        messages=[
            {"role": "system", "content": "You are a DevSecOps assistant. Summarize the risk, group duplicate CVEs and give fixes. Use only the data given."},
            {"role": "user", "content": json.dumps(rows, default=str)},
        ],
    )
    return {"build": build, "count": len(rows), "analysis": reply.choices[0].message.content}
EOF

cat > Dockerfile <<'EOF'
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn "psycopg[binary]" openai
COPY main.py .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF