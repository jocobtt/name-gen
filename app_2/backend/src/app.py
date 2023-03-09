from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware  # NEW
from pydantic import BaseModel, BaseSettings
import uvicorn
from tensorflow import keras
from tensorflow.keras.models import load_model

class Settings(BaseSettings):
    rnn_model_path: str = 'app/models/ml/model.h5'
    feature_names_path: str = 'app/models/ml/feature_names.json'
    words = []
    characters = []


settings = Settings()
app = FastAPI()

origins = [
    "http://localhost",
    "http://localhost:8080",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return "Welcome to baby name generator!"

@app.post("/random_generator/{gender}")
async def random_gen(gender: str):
    name = generate_name(gender)
    return {"name": name}


"""
# using RNN
@app.post("/predict/{gender}")
async def predict(gender: str):
    preds = model.predict(gender)
    return {"prediction": preds}

# visualize model 
@app.get("/model_summary")
async def model_summary():
    model_sum = model.summary()
    return {"model_summary": model_sum}

# generated names using LLM 
@app.get("/generated_names")
async def generated_names(gender: str):
    preds = model.predict(gender)
    return {"generated_names": preds}

"""
# mlops side of things - how model has been doing over time.. 

# model comparison 
#@app.get("/model_comparison")
#async def model_comparison():
#    model_comp = model.summary()
#    return {"model_comparison": model_comp}

def generate_name(gender):
    import markovify
    import pandas as pd
    from datasets import load_dataset
    # upload this dataset to cloud storage 
    data = load_dataset("jbrazzy/baby_names", split="train")

    df = data.to_pandas()


#    take out first column where second column is M 
    male_names = df[df["Sex"] == "M"]
    female_names = df[df["Sex"] == "F"]
    if gender == "female":
        model = markovify.Text(female_names.Names.tolist(), state_size=2)
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
    else:
        model = markovify.Text(male_names.Names.tolist(), state_size=2)
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
