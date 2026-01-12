from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, BaseSettings
import uvicorn
import pickle
from typing import Dict, Optional, List
import os
import openai
import requests
import json
from dotenv import load_dotenv

from langchain_ import NameCreator
from model_source.hugging_face_model import create_generator_for_api, NameGenerator
load_dotenv()

# Initialize legacy name creator
name_creator = NameCreator()

# Initialize HuggingFace generator (lazy loading - won't load model until first use)
hf_generator: Optional[NameGenerator] = None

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
    openai.api_key = os.environ.get("OPENAI_API_KEY")
    prompt = f'''Generate a baby name for a {data.gender} baby. Return a unique name, do not repeat. Limit the meaning to one sentence. Return the name in the following json format:
    {{
    name: "",
    meaning: "",
    origin: "",
    uniqueness: 0.0,
    }}'''
    headers = {"Content-Type": "application/json",
               "Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY")}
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
async def langchain_name_generator(data: LLMRequest):
    """Legacy LangChain-based name generator using OpenAI GPT-3.5"""
    openai.api_key = os.environ.get("OPENAI_API_KEY")
    name1_input = data.name1
    name2_input = data.name2
    gender_input = data.gender
    modelType = "gpt-3.5-turbo"
    result = name_creator.create_name(name1_input, name2_input, gender_input, modelType)
    return result

# ============================================================================
# NEW: HuggingFace Model Endpoints (Qwen/Llama/Mistral with 4-bit quantization)
# ============================================================================

class HFRequest(BaseModel):
    """Request model for HuggingFace generator"""
    name1: str
    name2: str
    gender: str
    num_names: Optional[int] = 1
    temperature: Optional[float] = 0.9
    backend: Optional[str] = "local"  # 'local' or 'openai'


class HFResponse(BaseModel):
    """Response model for HuggingFace generator"""
    names: List[str]
    model: str
    backend: str


def get_hf_generator() -> NameGenerator:
    """
    Lazy initialization of HuggingFace generator.
    Only loads model on first API call (prevents cold start issues).
    """
    global hf_generator
    if hf_generator is None:
        # Check if we should use fine-tuned adapter
        adapter_path = os.environ.get("HF_LORA_ADAPTER_PATH", None)
        model_name = os.environ.get("HF_MODEL_NAME", "Qwen/Qwen2.5-1.5B-Instruct")
        use_quant = os.environ.get("HF_USE_QUANTIZATION", "true").lower() == "true"

        hf_generator = create_generator_for_api(
            backend="local",
            model_name=model_name,
            adapter_path=adapter_path,
            use_quantization=use_quant,
        )
    return hf_generator


@app.post("/huggingface_generator", response_model=HFResponse)
async def huggingface_generator(data: HFRequest):
    """
    Modern HuggingFace-based name generator using Qwen/Llama/Mistral models.

    Features:
    - Local inference with 4-bit quantization (~750MB memory)
    - Supports custom model via HF_MODEL_NAME env var
    - Supports fine-tuned LoRA adapters via HF_LORA_ADAPTER_PATH env var
    - Optional OpenAI fallback backend
    - Generates 1-N names per request

    Example request:
    {
        "name1": "Emma",
        "name2": "Liam",
        "gender": "female",
        "num_names": 3,
        "temperature": 0.9,
        "backend": "local"
    }
    """
    try:
        # Get or initialize generator
        generator = get_hf_generator()

        # Override backend if requested (allows per-request backend selection)
        if data.backend != "local":
            generator = create_generator_for_api(backend=data.backend)

        # Generate names
        names = generator.generate(
            name1=data.name1,
            name2=data.name2,
            gender=data.gender,
            temperature=data.temperature,
            num_return_sequences=data.num_names,
        )

        return HFResponse(
            names=names,
            model=generator.model_name,
            backend=generator.backend
        )

    except Exception as e:
        # Return error in structured format
        return {
            "names": [],
            "model": "error",
            "backend": "error",
            "error": str(e)
        }


@app.post("/huggingface_generator_simple")
async def huggingface_generator_simple(data: LLMRequest):
    """
    Simplified HuggingFace endpoint compatible with existing LLMRequest format.
    Returns single name for backward compatibility with frontend.

    Use this as a drop-in replacement for /langchain_generator or /llm_generator.
    """
    try:
        generator = get_hf_generator()

        names = generator.generate(
            name1=data.name1 or "",
            name2=data.name2 or "",
            gender=data.gender or "neutral",
            temperature=0.9,
            num_return_sequences=1,
        )

        # Return in simple format (compatible with existing frontend)
        return {
            "name": names[0] if names else "Error: No name generated",
            "model": "huggingface",
            "backend": generator.backend
        }

    except Exception as e:
        return {"name": f"Error: {str(e)}", "error": str(e)}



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