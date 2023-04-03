FROM python:3.10-slim as builder

EXPOSE 8501
RUN mkdir -p /work
WORKDIR /work
# RUN apt-get update && \
#     apt-get install -y --no-install-recommends gcc
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt requirements.txt
COPY main_page.py /work/main_page.py
COPY ./pages /work/pages

RUN pip install --upgrade pip
RUN pip3 install -r requirements.txt

# final stage
FROM python:3.10-slim
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /work/main_page.py /work/main_page.py
COPY --from=builder /work/pages /work/pages
WORKDIR /work

EXPOSE 8501

ENV PATH="/opt/venv/bin:$PATH"
ENTRYPOINT ["streamlit", "run", "main_page.py", "--server.port=8501", "--server.address=0.0.0.0"]