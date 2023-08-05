from langchain.llms import OpenAI
from langchain.chat_models import ChatOpenAI
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
from langchain.callbacks import MlflowCallbackHandler

# memory
from langchain.memory import ChatMessageHistory, ConversationBufferMemory
import os
from dotenv import load_dotenv
import requests
import json
import openai
# mlflow integration 
import mlflow


def generate_api(data: TextRequest):
    openai.api_key = os.environ.get("VITE_OPENAI_API_KEY")
    prompt = f'''Generate a baby name for a {data.gender} baby. Return a unique name, do not repeat. Limit the meaning to one sentence. Return the name in the following json format:
    {{
    name: "",
    meaning: "",
    origin: "",
    uniqueness: 0.0,
    }}'''
    headers = {"Content-Type": "application/json",
               "Authorization": "Bearer " + os.environ.get("VITE_OPENAI_API_KEY")}
    requestOptions = {
        "messages": [{"role": "system", "content": prompt},],
        "model": "gpt-3.5-turbo",
        "temperature": 0.5,
        "max_tokens": 100,
    }
    try:
        response = requests.post("https://api.openai.com/v1/chat/completions", json = requestOptions, headers = headers)
        print("Raw response from OpenAI API:", response.json())
        #  return as json object 
        answer = response.json()["choices"][0]["message"]["content"]
        print(answer)
        parsedOutput = json.loads(answer)
        print(parsedOutput)
        return parsedOutput
    except Exception as e:
        print("Error with OpenAI API request", e)
        return {"error": "Error with OpenAI API request"}

# https://python.langchain.com/docs/integrations/providers/mlflow_tracking
def gen_langchain(data: TextRequest):
    # load the model
    load_dotenv()
    # load the model
    mlflow_callback = MlflowCallbackHandler()
    llm = OpenAI(
        model_name = "gpt-3.5-turbo", temperature = 0.5,
        callbacks = [mlflow_callback], verbose = True
    )
    # mlflow integration
    mlflow.set_tracking_uri("http://localhost:5000")
    mlflow.set_experiment("langchain")
    with mlflow.start_run():
        # load the model
        # mlflow integration
        mlflow.llm.log_predictions(inputs, outputs, prompts)
