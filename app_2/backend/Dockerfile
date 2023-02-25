# model docker file/mlflow - or do we want to store artifacts in s3 etc.? 

# fastapi 
FROM python:3.10-slim

EXPOSE 8080
RUN mkdir /work
WORKDIR /work
COPY requirements.txt requirements.txt
COPY app.py app.py

RUN pip3 install -r requirements.txt

CMD ["python3" , "app.py"]