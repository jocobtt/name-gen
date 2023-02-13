# model docker file/mlflow - or do we want to store artifacts in s3 etc.? 

# streamlit aspect of the model 
FROM python:3.10-slim

EXPOSE 8501
RUN mkdir /work
WORKDIR /work
COPY requirements.txt requirements.txt
COPY main_page.py main_page.py
COPY multiapp.py multiapp.py
COPY ./pages .

RUN pip3 install -r requirements.txt

CMD streamlit run main_page.py