from langchain.llms import OpenAI
from langchain.chat_models import ChatOpenAI
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
import transformers
from transfomers import GPT2Tokenizer, GPT2LMHeadModel
import os
from dotenv import load_dotenv

class HugName:
    def __init__(self):
        load_dotenv()
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.hug_api = os.environ.get("HUGGING_FACE_API_KEY")

def create_hugging_name():
    print("hugging face api key", os.environ.get("HUGGING_FACE_API_KEY"))
    tokenizer = GPT2Tokenizer.from_pretrained("gpt2")
    model = GPT2LMHeadModel.from_pretrained("gpt2")

    # provide conditional sentence to start with
    inputs = tokenizer.encode("The new born baby {gender}'s name is ", return_tensors = "pt")

    # generate a name 
    outputs = model.generate(inputs, max_length = 15, max_length = 30, top_k = 50, temperature = 0.7, top_p = 0.95, num_return_sequences = 1)
    
    for i, output in enumerate(outputs):
        print(tokenizer.decode(output, skip_special_tokens = True))

    return tokenizer.decode(output, skip_special_tokens = True)