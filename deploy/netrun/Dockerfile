FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/campus
COPY requirements.txt ./
RUN python -m pip install -r requirements.txt
COPY backend ./backend
COPY frontend ./frontend
COPY fixtures ./fixtures
COPY seed ./seed
COPY start_site.py ./
EXPOSE 8080
CMD ["python", "start_site.py"]
