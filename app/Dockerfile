# model docker file/mlflow - or do we want to store artifacts in s3 etc.? 

# streamlit aspect of the model 
FROM python:3.10-slim

EXPOSE 8501
RUN mkdir /work
WORKDIR /work
COPY requirements.txt requirements.txt
COPY test_app2.py test_app2.py
COPY multiapp.py multiapp.py
COPY ./apps .

RUN pip3 install -r requirements.txt

CMD streamlit run test_app2.py