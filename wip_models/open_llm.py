import mlflow 
import torch 
from tranformers import AutoTokenizer, RagRetriever, RagModel, RagSequenceForGeneration
from pinecone import Pinecone, PodSpec
import tiktoken
from openai import OpenAI
from dotenv import load_dotenv
import os 

# import langchain libraries
from langchain import HuggingFacePipeline
from langchain.chains import RetrievalQA
from langchain.vectorstores import Pinecone 


class HFOpen:
    def __init__(self) -> None:
        load_dotenv()
        self.api_key = os.getenv("OPENAI_API_KEY")
        pass


    # have one method that just compares the name embeddings

    # have another method that generates names from the embeddings etc.


# references - https://huggingface.co/docs/transformers/model_doc/rag
# https://github.com/pinecone-io/examples/blob/master/learn/generation/aws/sagemaker/sagemaker-huggingface-rag.ipynb
# https://www.youtube.com/watch?v=0xyXYHMrAP0&ab_channel=JamesBriggs
# https://github.com/maxpaynestory/LangChain-RAG-Pinecone-LLM-Conversational-AI