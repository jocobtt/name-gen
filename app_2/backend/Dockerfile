# model docker file/mlflow - or do we want to store artifacts in s3 etc.? 

# fastapi 
FROM python:3.10-slim as builder 

RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

EXPOSE 8080
RUN mkdir -p /work/train
WORKDIR /work
COPY requirements.txt requirements.txt
COPY src/app.py app.py
COPY src/train/female_model.pkl /train/female_model.pkl
COPY src/train/male_model.pkl /train/male_model.pkl

RUN pip install --upgrade pip
RUN pip3 install -r requirements.txt


# final stage 
FROM python:3.10-slim
COPY --from=builder /opt/venv /opt/venv
WORKDIR /work

ENV PATH="/opt/venv/bin:$PATH"
CMD ["python3", "app.py"]
