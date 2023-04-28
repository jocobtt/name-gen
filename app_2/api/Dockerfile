# fastapi 
FROM python:3.10-slim as builder 

ARG VITE_OPENAI_API_KEY

# RUN apt-get update && \
#     apt-get install -y --no-install-recommends gcc
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

EXPOSE 8000
RUN mkdir -p /work/src
WORKDIR /work
COPY requirements.txt requirements.txt
COPY src/app.py src/app.py
COPY src/train/female_model.pkl src/train/female_model.pkl
COPY src/train/male_model.pkl src/train/male_model.pkl

RUN pip install --upgrade pip
RUN pip3 install -r requirements.txt


# final stage 
FROM python:3.10-slim
RUN mkdir /work
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /work/src /work
WORKDIR /work

# set our environment variable 
ENV VITE_OPENAI_API_KEY=$VITE_OPENAI_API_KEY

EXPOSE 8000

ENV PATH="/opt/venv/bin:$PATH"
CMD ["python3", "app.py"]
