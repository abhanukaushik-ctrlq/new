FROM python:3.12-slim

# ffmpeg is required for MP3 conversion; node helps yt-dlp with YouTube challenges
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates nodejs npm \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir . \
 && pip install --no-cache-dir -U "yt-dlp[default]"

ENV HOST=0.0.0.0
EXPOSE 5000

# Render sets $PORT dynamically
CMD ["sh", "-c", "link2mp3 --host 0.0.0.0 --port ${PORT:-5000} --no-open"]
