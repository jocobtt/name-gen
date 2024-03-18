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
from lstm_gen import RNN

# Instantiate the model
model = RNN(hidden_size, output_size, bert_model_name, num_layers, dropout)

# Define the loss function, optimizer, and scheduler
criterion = nn.NLLLoss()
learning_rate = 0.0003
optimizer = Adam(model.parameters(), learning_rate)
scheduler = torch.optim.lr_scheduler.StepLR(optimizer, step_size=10, gamma=0.1)

# Start an MLflow run and log parameters
with mlflow.start_run():
    mlflow.log_param("learning_rate", learning_rate)
    mlflow.log_param("output_size", output_size)
    mlflow.log_param("hidden_size", hidden_size)

    # Train the model
    for epoch in range(num_epochs):
        for input_text, target_line_tensor in tqdm(train_data):
            # Train on one batch
            output, loss = train(input_text, target_line_tensor)

            # Log the loss
            mlflow.log_metric("loss", loss, step=epoch)

        # Step the scheduler
        scheduler.step()

    # Log the model
    mlflow.pytorch.log_model(model, "model")

def train(input_text, target_line_tensor):
    optimizer.zero_grad()
    hidden = model.initHidden()

    output, hidden = model(input_text, hidden)
    loss = 0
    for i in range(target_line_tensor.size(0)):
        loss += criterion(output[i], target_line_tensor[i])

    loss.backward()
    optimizer.step()
    return output, loss.item() / len(input_text)