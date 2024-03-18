from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
from langchain.chains import SimpleSequentialChain
from langchain.callbacks import MlflowCallbackHandler
from langchain.memory import ChatMessageHistory, ConversationBufferMemory
from transformers import AutoTokenizer, AutoModelForCausalLM
from transformers import TrainingArguments, Trainer
from datasets import load_dataset

import pinecone
import openai # for user input embeddings

import os
from dotenv import load_dotenv

class OpenGen:
    def __init__(self):
        load_dotenv()
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.pinecone_api_key = os.environ.get("PINECONE_API_KEY")
        self.pinecone_env = os.environ.get("PINECONE_ENV")
        self.pinecone_index = os.environ.get("PINECONE_INDEX")

    def train_model(self, dataset_path: str, model_name: str = 'gpt2'):
        # Load and tokenize the dataset
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        dataset = load_dataset('text', data_files=dataset_path)
        tokenized_dataset = dataset.map(lambda examples: tokenizer(examples['text']), batched=True)

        # Load the model
        model = AutoModelForCausalLM.from_pretrained(model_name)
        # look into using llama or something similar to train our model 
        # Define the training arguments
        training_args = TrainingArguments(
            output_dir='./results',          # output directory
            num_train_epochs=3,              # total number of training epochs
            per_device_train_batch_size=16,  # batch size per device during training
            per_device_eval_batch_size=64,   # batch size for evaluation
            warmup_steps=500,                # number of warmup steps for learning rate scheduler
            weight_decay=0.01,               # strength of weight decay
            logging_dir='./logs',            # directory for storing logs
        )

        # Create the Trainer and train
        trainer = Trainer(
            model=model,                         # the instantiated 🤗 Transformers model to be trained
            args=training_args,                  # training arguments, defined above
            train_dataset=tokenized_dataset,     # training dataset
        )

        trainer.train()

    # want to embed users input so that we can compare it to the names we generate
    def embed_user_input(self, user_input):
        openai.api_key = self.api_key
        MODEL = "ada"
        res = openai.Embedding.create(input = user_input, engine = MODEL)
        return res
    
    def generate_names(self, name1_input: str, name2_input: str, gender_input: str, randomness_val: int):
        template = PromptTemplate(
            f"""{name1} {name2} {gender}"""
        )

        prompt = template.render({"name1": name1_input, "name2": name2_input, "gender": gender_input})


        # Encode the prompt
        input_ids = self.tokenizer.encode(prompt, return_tensors='pt')

        # Generate a response
        output = self.model.generate(input_ids, max_length=50, temperature=randomness_val)

        # Decode the response
        generated_name = self.tokenizer.decode(output[:, input_ids.shape[-1]:][0], skip_special_tokens=True)

        return generated_name
    
