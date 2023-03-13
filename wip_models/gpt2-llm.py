# embed names using bert 
from transformers import BertModel, BertTokenizer
from transformers import GPT2LMHeadModel, GPT2Tokenizer
import torch

def embed_names(names):
    model_name = "bert-base-uncased"
    tokenizer = BertTokenizer.from_pretrained(model_name)
    model = BertModel.from_pretrained(model_name)

    names = ["james", "jane", "joseph", "josephi"] # will pull this from our dataset in huggingface later 

    # tokenize names
    inputs = tokenizer(names, padding = True, truncation = True, return_tensors = "pt")
    outputs = model(**inputs).last_hidden_state

    # extract embedding vectors for each name 
    embeddings = outputs.mean(dim=1)
    # convert the embeddings to numpy array
    embeddings = embeddings.detach().numpy()
    return embeddings

def train_model():
    model_name = "gpt2"
    tokenizer = GPT2Tokenizer.from_pretrained(model_name)
    model = GPT2LMHeadModel.from_pretrained(model_name)

    # define prompt and generate new names 
    prompt = "Generate names for children using these embeddings: "
    generated = tokenizer.encode(prompt, return_tensors = "pt")
    context = torch.tensor([generated])
    past = None

    for i in range(10):
        output, past = model(context, past = past)
        token = torch.argmax(output[0, -1, :])
        generated += [token.tolist()]
        context = token.unsqueeze(0).unsqueeze(0)
    
    name = tokenizer.decode(generated)
    return name