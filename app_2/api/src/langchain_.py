# function to use langchain to generate the names for us given the inputs
from langchain.llms import OpenAI
from langchain.chat_models import ChatOpenAI
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
# memory
from langchain.memory import ChatMessageHistory, ConversationBufferMemory
import os
from dotenv import load_dotenv

# embed the names and add memory to it so that we don't repeat the names we generate
# https://twitter.com/calvinhoenes/status/1642441789033578498?s=46&t=bKy5KlumLxYm_Hd9mxsWQA


# if __name__ == "__main__":
#     res = create_name(name1_input = "Katherine", name2_input = "Umesh", gender_input = "male", modelType = "gpt-3.5-turbo")
#     print(res)


## Class rendition 
class NameCreator:
    def __init__(self):
        load_dotenv()
        self.api_key = os.environ.get("OPENAI_API_KEY")

def create_name(name1_input: str, name2_input: str, gender_input: str, modelType: str): # inspo: bool,
    
    llm = ChatOpenAI(temperature = 0.9, verbose = True, model_name = modelType, max_tokens = 50)
    prompt1 = PromptTemplate(
        input_variables = ["name1", "name2", "gender"],
        template = """You are the world's best name creator for baby names. Given the baby's {gender} and the parents' names {name1} and {name2}, you create the perfect name for the baby. Avoid anything that sounds like the parents names.
        Randomize how unique of a name you return and the origin of the names.
        Return the name in the following json format:
        {{
            name: "",
            meaning: "",
            origin: "",
            uniqueness: 0.0,
        }}
        """,
    )

    #memory =  ConversationBufferMemory(memory_key = "name1", memory_size = 100, verbose = True)
    # llm chain 
    chain1 = LLMChain(llm = llm, prompt = prompt1, output_key = "name") # memory = memory,
    result = chain1.predict(name1 = name1_input, name2 = name2_input, gender = gender_input)
    return result
    # create sequential chain? 
    # chain2 = SimpleSequentialChain(llm = llm, prompt = prompt1, output_key = "name", memory = memory, verbose = True)
    #return name_out
    