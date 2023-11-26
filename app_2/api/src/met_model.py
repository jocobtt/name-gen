from langchain.chains import ConversationalRetrievalChain
from langchain.embeddings import HuggingFaceEmbeddings
from langchain.llms import LlamaCpp
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.vectorstores import FAISS
from langchain.memory import ConversationBufferMemory
from langchain.prompts import PromptTemplate

import os 
from dotenv import load_dotenv



class MistralCreator:
    def __init__(self):
       load_dotenv()
       self.api_key = os.environ.get("OPENAI_API_KEY")
       # self.huggingface_api = os.environ.get("HUGGING_FACE_API")


    def create_chain(model_name, top_num):
       llm = LlamaCpp(
       streaming = True,
       model_path = model_name,
       temperature = 0.75,
       top_p = top_num,
       verbose = True,
       n_ctx = 4096 # what's this
    )

    memory = ConversationBufferMemory(memory_key = "chat_history", return_messages = True) # want memory but maybe a bit different  
    
    
       
