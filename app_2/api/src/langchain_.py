# function to use langchain to generate the names for us given the inputs
from langchain.llms import OpenAI
from langchain.chains import LLMChain, ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
# memory
from langchain.memory import ChatMessageHistory, ConversationBufferMemory
import os
from dotenv import load_dotenv

# embed the names and add memory to it so that we don't repeat the names we generate
# https://twitter.com/calvinhoenes/status/1642441789033578498?s=46&t=bKy5KlumLxYm_Hd9mxsWQA

def create_name(name1: str, name2: str, gender: str, inspo: bool, modelType: str):
    load_dotenv()
    os.environ.get("OPENAI_API_KEY")
    
    llm = ChatOpenAI(temperature = 0.5, verbose = True, model_name = modelType)
    prompt1 = PromptTemplate(
        input_variables = ["name1", "name2", "gender"],
        template = f"""You are the world's best name creator for baby names. Use the baby's {gender}, parent's {name1} and parent's {name2} to create a unique name for a baby that is appropriate.""",
    )
    #     prompt = f'''Generate a baby name for a {data.gender} baby. Return a unique name, do not repeat. Limit the meaning to one sentence. Return the name in the following json format:
    # {{
    # name: "",
    # meaning: "",
    # origin: "",
    # uniqueness: 0.0,
    # }}'''
    memory =  ConversationBufferMemory(memory_key = "name1", memory_size = 100, verbose = True)
    # llm chain 
    chain1 = LLMChain(llm = llm, prompt = prompt1, output_key = "name", memory = memory, verbose = True)
    name_out = chain1.run(name1 = name1, name2 = name2, gender = gender)

    return name_out