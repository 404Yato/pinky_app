FROM python:3.14.2-slim-bookworm

WORKDIR /app

ARG REQUIREMENTS_FILE=requirements.txt

COPY requirements*.txt ./

RUN pip install --no-cache-dir -r ${REQUIREMENTS_FILE}

COPY . .

RUN chmod +x entrypoint.sh

EXPOSE 8000

CMD ["./entrypoint.sh"]
