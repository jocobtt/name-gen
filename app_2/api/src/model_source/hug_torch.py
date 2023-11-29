# use a pretrained model from huggingface 
# and build layers on top of it to create a new model
# import my libraries 

import mlflow 
import os
import polars as pl
import torch
import torch.nn as nn
import torch.onnx
from datasets import load_dataset
from tqdm import tqdm


import transformers 
from transformers import BertTokenizer, BertModel, BertForMaskedLM, BertForSequenceClassification

from dotenv import load_dotenv


# load bert model 
tokenizer = BertTokenizer.from_pretrained('bert-base-uncased') # or another model that we want to try and use 
# resources 
model = BertModel.from_pretrained('bert-base-uncased') # or another model that we want to try and use, add num_labels 

# load our data
def load_data():
    train_data = load_dataset('jbrazzy/baby_names', split='train')
    val_data = load_dataset('jbrazzy/baby_names', split='test')
    # only want to use the name column 
    train_data = train_data['name']
    val_data = val_data['name']
    # do we need to embed our data at all?
    return train_data, val_data
# will probably need to convert these to be pytorch native 

class BertLSTM(nn.Module):
    def __init__(self, bert_model, hidden_size, num_layers, dropout=0.5, bidirectional=False):
        super(BertLSTM, self).__init__()
        self.bert = bert_model
        self.lstm = nn.LSTM(bert_model.config.hidden_size, hidden_size, num_layers, dropout=dropout, bidirectional=bidirectional, batch_first=True)
        self.classifier = nn.Linear(hidden_size * 2 if bidirectional else hidden_size, bert_model.config.vocab_size)
        
    def forward(self, input_ids, attention_mask=None):
        # Pass input through BERT
        with torch.no_grad():  # We don't need gradients for BERT during training
            outputs = self.bert(input_ids=input_ids, attention_mask=attention_mask)
            sequence_output = outputs.last_hidden_state
            
        # Pass BERT outputs through LSTM
        lstm_output, _ = self.lstm(sequence_output)
        logits = self.classifier(lstm_output)
        
        return logits


# save the model with onnx 
def save_model(model):
    print("saving model")
    # are there other ways to do this? How does it get saved to a bin? 
    torch.onnx.export(model, input_ids, attention_mask, output_file, export_params=True, opset_version=10, do_constant_folding=True, input_names=['input_ids', 'attention_mask'], output_names=['output'], dynamic_axes={'input_ids': {0: 'batch_size'}, 'attention_mask': {0: 'batch_size'}, 'output': {0: 'batch_size'}})

# train our lstm model 
def train():
    print("training lstm model")
    hidden_size = 256
    num_layers = 2
    dropout = 0.5
    bidirectional = True # bidirectional means that the LSTM will read the input sequence both forwards and backwards and concatenate the final hidden state representations from both directions.

    model = BertLSTM(model, hidden_size, num_layers, dropout, bidirectional)
    # feed metrics through mlflow 

# https://discuss.huggingface.co/t/how-to-add-rnn-layer-on-top-of-huggingface-bert-model/3256
# https://www.youtube.com/watch?v=ntz160EnWIc&ab_channel=NicolaiNielsen
# https://huggingface.co/docs/transformers/training
# https://github.com/huggingface/text-generation-inference


# Data Preparation: Ensure your data is preprocessed and tokenized correctly for BERT.
# Loss Function: Depending on your exact task, you might need a specific loss function (like CrossEntropyLoss for classification tasks).
# Training Loop: Implement a training loop that feeds data to the model, calculates loss, and updates model weights.
# Model Complexity: BERT-LSTM can be a heavy model, requiring substantial computational resources, especially for training.
# Sequence Generation: Name generation is a sequence generation problem, so you'll need appropriate strategies for generating coherent and relevant text from the model.