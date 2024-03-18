from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware  
from pydantic import BaseModel, BaseSettings
import uvicorn
import pickle
from typing import Dict, Optional
import os 
import openai
import requests
import json
from dotenv import load_dotenv

from langchain_ import NameCreator
from open_gen import OpenGen
load_dotenv()

name_creator = NameCreator()

class TextRequest(BaseModel):
    gender: Optional[str] 

class LLMRequest(BaseModel):
    gender: Optional[str]
    name1: Optional[str]
    name2: Optional[str]

#settings = Settings()
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# https://testdriven.io/blog/developing-a-single-page-app-with-fastapi-and-vuejs/
# https://blog.logrocket.com/deploying-fastapi-applications-to-vercel/
@app.get("/")
def home():
    return "Welcome to baby name generator!"

@app.post("/random_generator_5") 
async def random_five_gen(data: TextRequest):
    gender = data.gender
    name = generate_name_5(gender)
    return {"name": name}

@app.post("/random_generator")
async def random_gen(data: TextRequest):
    gender = data.gender
    name = generate_name(gender)
    return {"name": name}

@app.post("/llm_generator")
async def generate(data: TextRequest):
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
        return {"error": str(e)}

@app.post("/langchain_generator")
async def NameCreator(data: LLMRequest):
    openai.api_key = os.environ.get("OPENAI_API_KEY")
    name1_input = data.name1
    name2_input = data.name2
    gender_input = data.gender
    modelType = "gpt-3.5-turbo"
    result = name_creator.create_name(name1_input, name2_input, gender_input, modelType)
    return result

# https://www.linkedin.com/posts/marie-stephen-leo_generativeai-llm-nlp-activity-7150478847262507008-j9mh?utm_source=share&utm_medium=member_desktop

@app.post("/open_gen")
async def OpenGen(data: LLMRequest) -> Dict[str, str]:
    openai.api_key = os.environ.get("OPENAI_API_KEY")
    name1_input = data.name1
    name2_input = data.name2
    gender_input = data.gender
    result = OpenGen.generate_name(name1_input, name2_input, gender_input)
    return result

# https://blog.logrocket.com/deploying-fastapi-applications-to-vercel/
# https://github.com/marcorichetta/fastapi-vercel
#@app.post("/rnn_generator")
#async def rnn_gen(data: TextRequest):
#    gender = data.gender
#    name = generate_name(gender)
#    return {"name": name}


# mlops side of things - how model has been doing over time.. 

def generate_name_5(gender):
    #import markovify
    if gender == "female":
        # load pickle file
        model = load_model("./train/female_model.pkl")
        names = sorted([model.make_short_sentence(max_chars=25, test_output=False, tries = 100) for i in range(5)])
        return names[:5]
    else:
        # load pickle file
        model = load_model("./train/male_model.pkl")
        names = sorted([model.make_short_sentence(max_chars=25, test_output=False, tries = 100) for i in range(5)])
        return names[:5]

def generate_name(gender):
    #import markovify
    if gender == "female":
        # load pickle file
        model = load_model("./train/female_model.pkl")
        name = model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
        return name
    else:
        # load pickle file
        model = load_model("./train/male_model.pkl")
        name = model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
        return name

def load_model(model_name):
    with open(model_name, 'rb') as f:
        model = pickle.load(f)
    return model

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)