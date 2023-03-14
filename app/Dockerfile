# model docker file/mlflow - or do we want to store artifacts in s3 etc.? 

# streamlit aspect of the model 
FROM python:3.10-slim as builder 

EXPOSE 8501
RUN mkdir /work
WORKDIR /work
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt requirements.txt
COPY main_page.py main_page.py
COPY ./pages .

RUN pip install --upgrade pip
RUN pip3 install -r requirements.txt

# final stage 
FROM python:3.10-slim
COPY --from=builder /opt/venv /opt/venv
WORKDIR /work

ENV PATH="/opt/venv/bin:$PATH"
CMD streamlit run main_page.py