from fastapi import FastAPI
#from fastapi.middleware.cors import CORSMiddleware  # NEW
from pydantic import BaseModel, BaseSettings
import uvicorn
import pickle
from typing import Dict, Optional
import os 
import openai
import requests
#class Settings(BaseSettings):
#    rnn_model_path: str = 'app/models/ml/model.h5'
#    feature_names_path: str = 'app/models/ml/feature_names.json'
#    words = []
#    characters = []

openai.api_key = os.environ.get("OPENAI_API_KEY")

class TextRequest(BaseModel):
    gender: Optional[str] 

class Prompt(BaseModel):
    prompt: Optional[str]

#settings = Settings()
app = FastAPI()

origins = [
    "http://localhost",
    "http://localhost:8000",
]

#app.add_middleware(
#    CORSMiddleware,
#    allow_origins=origins,
#    allow_credentials=True,
#    allow_methods=["*"],
#    allow_headers=["*"],
#)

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
async def generate(prompt: Prompt, data: TextRequest):
    try:
        response = openai.Completion.create(
            engine="davinci",
            prompt=prompt.prompt,
            max_tokens = 50,
            temperature=0.9,
            top_p=1,
            frequency_penalty=0.0,
            presence_penalty=0.0,
            stop = None,
            n = 1,
        )
        return {"name": response.choices[0].text}
    except Exception as e:
        return {"error": e}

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
        name = sorted(model.make_short_sentence(max_chars=25, test_output=False, tries = 100))
        return name
    else:
        # load pickle file
        model = load_model("./train/male_model.pkl")
        name = sorted(model.make_short_sentence(max_chars=25, test_output=False, tries = 100))
        return name

def load_model(model_name):
    with open(model_name, 'rb') as f:
        model = pickle.load(f)
    return model

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)