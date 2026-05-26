from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import pickle
from typing import Optional, List
import os
from dotenv import load_dotenv

from agents import basic_name_agent, smart_name_agent, NameGenDeps
from model_source.hugging_face_model import create_generator_for_api, NameGenerator
from vector_search import VectorSearchService, get_vector_search_service
from name_dataset import NameDataset, get_name_dataset
load_dotenv()

# Initialize HuggingFace generator (lazy loading - won't load model until first use)
hf_generator: Optional[NameGenerator] = None

# Singletons initialized on startup
_vector_search: Optional[VectorSearchService] = None
_name_dataset: Optional[NameDataset] = None

class TextRequest(BaseModel):
    gender: Optional[str] 

class LLMRequest(BaseModel):
    gender: Optional[str]
    name1: Optional[str]
    name2: Optional[str]


class SmartNameRequest(BaseModel):
    gender: str
    name1: Optional[str] = None
    name2: Optional[str] = None
    background1: Optional[str] = None
    background2: Optional[str] = None
    last_name: Optional[str] = None
    siblings: Optional[List[str]] = []
    traditions: Optional[str] = None
    styles: Optional[List[str]] = []
    length: Optional[str] = None
    starting_letter: Optional[str] = None
    names_to_avoid: Optional[List[str]] = []
    liked_names: Optional[List[str]] = []


class SimilarNamesRequest(BaseModel):
    query_name: str
    sex: Optional[str] = None     # "M", "F", or None for unfiltered
    top_k: Optional[int] = 10     # clamped to 1-50


class SimilarNameResult(BaseModel):
    name: str
    sex: str
    score: float
    count: int


class SimilarNamesResponse(BaseModel):
    results: List[SimilarNameResult]
    query_name: str
    backend: str


#settings = Settings()
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.on_event("startup")
async def startup_event():
    global _vector_search, _name_dataset
    _vector_search = get_vector_search_service()
    _name_dataset = get_name_dataset()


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
    prompt = f"Generate a baby name for a {data.gender} baby. Return one unique, creative name."
    try:
        result = await basic_name_agent.run(prompt)
        return result.output.model_dump()
    except Exception as e:
        return {"error": str(e)}

@app.post("/langchain_generator")
async def langchain_name_generator(data: LLMRequest):
    """Name generator from parent context (formerly LangChain, now pydantic-ai)."""
    parts = [f"Generate a baby name for a {data.gender} baby."]
    if data.name1 or data.name2:
        parents = " and ".join(filter(None, [data.name1, data.name2]))
        parts.append(f"The parents' names are {parents}.")
        parts.append("Avoid names that sound similar to the parents' names.")
    parts.append("Be creative and vary the cultural origin.")
    try:
        result = await basic_name_agent.run(" ".join(parts))
        return result.output.model_dump()
    except Exception as e:
        return {"error": str(e)}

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



@app.post("/similar_names", response_model=SimilarNamesResponse)
async def similar_names(data: SimilarNamesRequest):
    top_k = max(1, min(data.top_k or 10, 50))
    sex_filter = data.sex.upper() if data.sex else None
    try:
        results = _vector_search.search(data.query_name, sex_filter, top_k)
        return SimilarNamesResponse(
            results=[SimilarNameResult(name=r.name, sex=r.sex, score=r.score, count=r.count) for r in results],
            query_name=data.query_name,
            backend=os.environ.get("VECTOR_BACKEND", "opensearch"),
        )
    except Exception as e:
        return {"error": str(e)}


def build_smart_prompt(data: SmartNameRequest) -> str:
    sections = [f"Baby's gender: {data.gender}"]

    parents = []
    if data.name1:
        p = data.name1 + (f" ({data.background1} background)" if data.background1 else "")
        parents.append(p)
    if data.name2:
        p = data.name2 + (f" ({data.background2} background)" if data.background2 else "")
        parents.append(p)
    if parents:
        sections.append("Parents: " + " and ".join(parents))

    if data.last_name:
        sections.append(f"Family last name: {data.last_name}")
    if data.siblings:
        sections.append(f"Siblings: {', '.join(data.siblings)}")
    if data.traditions:
        sections.append(f"Naming traditions: {data.traditions}")

    prefs = []
    if data.styles:
        prefs.append("Style: " + ", ".join(data.styles))
    if data.length:
        prefs.append(f"Length: {data.length}")
    if data.starting_letter:
        prefs.append(f"Must start with: {data.starting_letter.upper()}")
    if prefs:
        sections.append("Preferences: " + "; ".join(prefs))

    if data.names_to_avoid:
        sections.append("Avoid these names: " + ", ".join(data.names_to_avoid))

    if data.liked_names:
        sections.append(
            "Previously liked names (use each as a seed query for search_similar_names): "
            + ", ".join(data.liked_names)
        )

    context = "\n".join(f"- {s}" for s in sections)

    constraints = []
    if data.last_name:
        constraints.append(f"The full name must flow naturally with the last name '{data.last_name}' and the initials should not spell anything unfortunate.")
    if data.siblings:
        sib_list = ", ".join(data.siblings)
        constraints.append(f"The name must be clearly distinct from siblings ({sib_list}) — avoid rhyming or sharing a first letter.")
    constraints_text = "\n".join(f"- {c}" for c in constraints) if constraints else "- None"

    return f"""FAMILY CONTEXT:
{context}

HARD CONSTRAINTS:
{constraints_text}

Based on this specific family's context, suggest one perfect baby name. Avoid generic choices — the name should genuinely reflect this family's heritage, preferences, and situation."""


@app.post("/smart_generator")
async def smart_name_generator(data: SmartNameRequest):
    try:
        deps = NameGenDeps(vector_search=_vector_search, dataset=_name_dataset)
        result = await smart_name_agent.run(build_smart_prompt(data), deps=deps)
        return result.output.model_dump()
    except Exception as e:
        return {"error": str(e)}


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