FROM ghcr.io/home-assistant/base-python:3.13-alpine3.24
ARG BUILD_VERSION
ARG BUILD_ARCH
LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="app" io.hass.arch="${BUILD_ARCH}"
WORKDIR /app
RUN apk add --no-cache ffmpeg poppler-utils tesseract-ocr tesseract-ocr-data-eng
RUN pip install --no-cache-dir Pillow==13.0.0 pypdf==6.21.2 websocket-client==1.9.0
COPY hermes_tasks.py google_oauth.py google_calendar.py google_callback.py google_calendar_ui.js ha_calendar.py calendar_appointments.py appointments.py frontdesk_live.py frontdesk.js frontdesk.css dialog.py voice.py workflows.py knowledge.py submissions.py receipt_ocr.py submissions_server.py bookkeeping_reports.py bookkeeping_export.py bookkeeping.py bookkeeping_sync.py atlas_billomat_client.py app.py telegram_bridge.py mail_client.py online_client.py jobs.py index.html style.css app.js profile.json /app/
RUN python3 -c "from PIL import Image; from pypdf import PdfReader; import receipt_ocr" \
    && tesseract --list-langs | grep -qx eng \
    && pdftoppm -v
ENV PYTHONUNBUFFERED=1
CMD ["python3", "/app/app.py"]
