import torch
from transformers import BertTokenizer, BertForSequenceClassification
from torch.utils.data import TensorDataset, random_split
from torch.utils.data import DataLoader, RandomSampler, SequentialSampler
from transformers import AdamW, get_linear_schedule_with_warmup
from tqdm import tqdm
from langchain.llms.base import LLM, BaseLLM
from langchain.llms import HuggingFaceHub, OpenLLM
from langchain.callbacks import MlflowCallbackHandler
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate
import pinecone
import mlflow
from dotenv import load_dotenv
import os
import logging

class HuggingFaceLLM(BaseLLM):
    def __init__(self, gender, name1, name2, randomness, prompt, index_name):
        load_dotenv()
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.pinecone_api_key = os.environ.get("PINECONE_API_KEY")
        self.prompt = prompt
        self.index_name = index_name
        self.gender = gender
        self.randomness = randomness
        self.name1 = name1
        self.name2 = name2
        pinecone.init(api_key=self.pinecone_api_key, environment='gcp-starter')
        self.vector_db = pinecone.Index(index_name)

    # create name function 
    def create_name(self,name1: str, name2: str, gender: str):
        mlflow_callback = MlflowCallbackHandler()
        llm = OpenLLM(temperature = 0.9, verbose = True, model_name = "gpt-3.5-turbo", callbacks = [mlflow_callback], model_id = "gpt", max_tokens = 50)
        prompt1 = PromptTemplate(
            input_variables = ["name1", "name2", "gender"],
            template = self.prompt
        )
        chain1 = LLMChain(llm = llm, prompt = prompt1, output_key = "name")
        result = chain1.predict(name1, name2, gender)
        return result








# another attempt 
# Load the tokenizer and model
tokenizer = BertTokenizer.from_pretrained('bert-base-uncased')
model = BertForSequenceClassification.from_pretrained('bert-base-uncased', num_labels=2)

# Load and preprocess the dataset
dataset = ... # Load your custom dataset here
input_ids = []
attention_masks = []
labels = []

for text, label in dataset:
    encoded_dict = tokenizer.encode_plus(
                        text,                      
                        add_special_tokens = True, 
                        max_length = 64,           
                        pad_to_max_length = True,
                        return_attention_mask = True, 
                        return_tensors = 'pt'
                   )
    
    input_ids.append(encoded_dict['input_ids'])
    attention_masks.append(encoded_dict['attention_mask'])
    labels.append(torch.tensor(label))

input_ids = torch.cat(input_ids, dim=0)
attention_masks = torch.cat(attention_masks, dim=0)
labels = torch.stack(labels)

# Split the dataset into training and validation sets
dataset = TensorDataset(input_ids, attention_masks, labels)
train_size = int(0.8 * len(dataset))
val_size = len(dataset) - train_size
train_dataset, val_dataset = random_split(dataset, [train_size, val_size])

# Create data loaders
batch_size = 32
train_dataloader = DataLoader(
            train_dataset,
            sampler = RandomSampler(train_dataset),
            batch_size = batch_size
        )

validation_dataloader = DataLoader(
            val_dataset,
            sampler = SequentialSampler(val_dataset),
            batch_size = batch_size
        )

# Set up the optimizer and learning rate scheduler
optimizer = AdamW(model.parameters(),
                  lr = 2e-5,
                  eps = 1e-8
                )
epochs = 4
total_steps = len(train_dataloader) * epochs
scheduler = get_linear_schedule_with_warmup(optimizer,
                                            num_warmup_steps = 0,
                                            num_training_steps = total_steps)

# Fine-tune the model
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model.to(device)
for epoch in range(epochs):
    model.train()
    for step, batch in enumerate(train_dataloader):
        batch_input_ids = batch[0].to(device)
        batch_attention_masks = batch[1].to(device)
        batch_labels = batch[2].to(device)
        
        model.zero_grad()
        outputs = model(batch_input_ids, 
                        token_type_ids=None, 
                        attention_mask=batch_attention_masks, 
                        labels=batch_labels)
        loss = outputs.loss
        logits = outputs.logits
        
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        scheduler.step()
    
    # Evaluate the model on the validation set
    model.eval()
    eval_loss, eval_accuracy = 0, 0
    nb_eval_steps, nb_eval_examples = 0, 0
    for batch in validation_dataloader:
        batch_input_ids = batch[0].to(device)
        batch_attention_masks = batch[1].to(device)
        batch_labels = batch[2].to(device)
        
        with torch.no_grad():
            outputs = model(batch_input_ids, 
                            token_type_ids=None, 
                            attention_mask=batch_attention_masks)
            logits = outputs.log