import pandas as pd 
import mlflow 
import os
import torch 
import torch.nn as nn
import torch.utils.data
from torch.optim import Adam, lr_scheduler
from torch.autograd import Variable 
from transformers import BertModel, BertTokenizer
from tqdm import tqdm

class RNN(nn.Module):
    def __init__(self, hidden_size, output_size, bert_model_name='bert-base-uncased', num_layers=2, dropout=0.5):
        super(RNN, self).__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers

        # Load pre-trained BERT model
        self.bert = BertModel.from_pretrained(bert_model_name)
        self.bert_tokenizer = BertTokenizer.from_pretrained(bert_model_name)

        # LSTM layer
        self.lstm = nn.LSTM(self.bert.config.hidden_size, hidden_size, num_layers=num_layers, dropout=dropout)
        self.toProbNextLetter = nn.Linear(hidden_size, output_size)
        self.softmax = nn.LogSoftmax(dim=1)

    def forward(self, input_text, hidden):
        # Encode input text with BERT tokenizer and model
        input_ids = self.bert_tokenizer(input_text, return_tensors='pt').input_ids
        bert_output = self.bert(input_ids).last_hidden_state

        # Pass BERT output through LSTM
        lstm_out, hidden = self.lstm(bert_output, hidden)

        # Linear layer and softmax
        output = self.softmax(self.toProbNextLetter(lstm_out.view(-1, self.hidden_size)))
        return output, hidden

    def initHidden(self):
        return (torch.zeros(self.num_layers, 1, self.hidden_size), torch.zeros(self.num_layers, 1, self.hidden_size))

# https://pytorch.org/tutorials/intermediate/char_rnn_generation_tutorial.html
# https://github.com/smirzaei/pytorch-generating-names-rnn
#https://www.kaggle.com/code/aswin0821/generating-names-using-character-level-rnn
# https://tugot17.github.io/data-science-blog/rnn/tutorial/2020/09/30/Character-level-text-generation-with-RNNs.html
# https://www.youtube.com/watch?v=WujVlF_6h5A&ab_channel=AladdinPersson