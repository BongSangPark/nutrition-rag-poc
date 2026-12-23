FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=80 \
    FASTEMBED_CACHE_PATH=/opt/fastembed
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY rag.py store.py accounts.py app.py ./
# Bake the checked model into the image so a cold start does not fetch model weights.
RUN python -c "from rag import encoder; encoder()"
ENV HF_HUB_OFFLINE=1
CMD ["sh", "-c", "exec streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-80} --server.headless=true --browser.gatherUsageStats=false"]
