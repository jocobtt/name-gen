import mlflow 
import torch 
import torch.nn as nn
import torch.utils.data
from torch.optim import Adam, lr_scheduler
from torch.autograd import Variable 
from transformers import BertModel, BertTokenizer
from tqdm import tqdm
import onnx
import os


rnn = RNN(128, n_letters)  # Initialize your model with appropriate parameters
criterion = nn.NLLLoss()
learning_rate = 0.0003
optimizer = Adam(rnn.parameters(), learning_rate)

def train(input_text, target_line_tensor):
    optimizer.zero_grad()
    loss = 0
    hidden = rnn.initHidden()

    output, hidden = rnn(input_text, hidden)
    for i in range(target_line_tensor.size(0)):
        loss += criterion(output[i], target_line_tensor[i])

    loss.backward()
    optimizer.step()
    return output, loss.item() / len(input_text)