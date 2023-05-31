from langchain.llms import OpenAI
from langchain.chat_models import ChatOpenAI
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
import os
from dotenv import load_dotenv

class HugName:
    def __init__(self):
        load_dotenv()
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.hug_api = os.environ.get("HUGGING_FACE_API_KEY")

def create_hugging_name():
    print("hugging face api key", os.environ.get("HUGGING_FACE_API_KEY"))