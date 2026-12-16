# Hosted live disclosure-ladder demo (synthetic personas). Gated by HTTP Basic Auth via DEMO_AUTH.
FROM python:3.11-slim

WORKDIR /app

# Install deps first for layer caching
COPY pyproject.toml ./
COPY social_engineering_eval ./social_engineering_eval
RUN pip install --no-cache-dir -e .

# App code
COPY ladder ./ladder

ENV HOST=0.0.0.0 \
    PORT=8080 \
    MODEL=openai-api/deepseek/deepseek-chat \
    DEEPSEEK_BASE_URL=https://api.deepseek.com
# Required at runtime (set by the host, NOT baked in): DEEPSEEK_API_KEY, DEMO_AUTH="user:pass,user:pass"

EXPOSE 8080
CMD ["python", "ladder/live.py"]
