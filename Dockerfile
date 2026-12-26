FROM python:3.13-slim
WORKDIR /app
COPY solution.py /app/solution.py
COPY assets /app/assets
EXPOSE 8768
CMD ["sh", "-c", "python solution.py --host 0.0.0.0 --port ${PORT:-8768}"]
