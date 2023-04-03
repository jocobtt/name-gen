import pandas as pd 
import mlflow 
import os
import torch 
import torch.nn as nn
import torch.utils.data
from torch.optim import Adam, lr_scheduler

import torch.nn.functional as F
import lightning as L
import pytorch_lightning as pl 
from pytorch_lightning import Trainer, loggers 
from pytorch_lightning.callbacks import ModelCheckpoint
from datasets import load_dataset
import onnx

# set our logger for our model - we will use mlflow 
logger = loggers.MLFlowLogger(experiment_name='lstm_gen', tracking_uri='http://localhost:5000')

# step 1 - load data
def load_data():
    train_data = load_dataset('jbrazzy/baby_names', split='train')
    val_data = load_dataset('jbrazzy/baby_names', split='test')
    # only want to use the name column 
    train_data = train_data['name']
    val_data = val_data['name']
    # do we need to embed our data at all?
    return train_data, val_data

class RNN(L.LightningModule):
    def __init__(self, input_size, hidden_size, embedding_size, n_categories, n_layers, output_size, p):
        super().__init__()
        self.criterion = nn.CrossEntropyLoss()

        self.n_layers = n_layers
        self.hidden_size = hidden_size

        self.embedding = nn.Embedding(input_size+n_categories, embedding_size)
        self.lstm = nn.LSTM(embedding_size, hidden_size, n_layers, dropout=p)
        self.out_fc = nn.Linear(hidden_size, output_size)

        self.dropout = nn.Dropout(p)

    def forward(self, batch_of_category, batch_of_letter, hidden, cell):
        # letter level oporations 
        embedding = self.dropout(self.embedding(batch_of_letter))
        category_plus_letter = torch.cat((batch_of_category, embedding), 1)        

        # sequence length = 1
        category_plus_letter = category_plus_letter.unsqueeze(1)
        out, (hidden, cell) = self.lstm(category_plus_letter, (hidden, cell))
        out = self.out_fc(out)
        out = self.squeeze(1)
        return out, (hidden, cell)
    
    def configure_optimizers(self):
        optimizer = Adam(self.parameters(), self.lr)
        scheduler = lr_scheduler.StepLR(optimizer, step_size = 7, gamma=0.1)
        return [optimizer], [scheduler]
    
    def training_step(self, batch, batch_idx):
        item_dict = batch 
        loss = 0
        batch_of_category = item_dict['category_tensors']

        hidden, cell = torch.zeros(self.n_layers, 1, self.hidden_size).to(self.device)

        # loop over letters 
        for i in range(item_dict['letter_tensors'].size(1)):
            batch_of_letter = item_dict['letter_tensors'][:, i]
            output, (hidden, cell) = self(batch_of_category, batch_of_letter, hidden, cell)
            loss += self.criterion(output, item_dict['target_tensors'][:, i])
        loss = loss/(i+1)
        mlflow_logs = {'train_loss': loss}
        return {'loss': loss, 'log': mlflow_logs}
    
    def init_hidden(self, batch_size):
        hidden = torch.zeros(self.n_layers, batch_size, self.hidden_size)
        cell = torch.zeros(self.n_layers, batch_size, self.hidden_size)
        return hidden, cell
    
# step 3 - train
dm = DataModule(1) 
RNN = RNN(input_size = ds.n_tokens, hidden_size = 256, embedding_size = 128, 
          n_layers = 2, n_categories = ds.n_categories, output_size = ds.n_tokens, p = 0.3)
trainer = L.Trainer(max_epochs = 3, logger = logger, gpu = 1, early_stop_callback = False, checkpoint_callback= False,) # can add our args inside here for max_epochs etc. 
trainer.fit(RNN, data.DataLoader(train_data), data.DataLoader(val_data))

# save our model to onnx
with tempfile.NamedTemporaryFile() as tmpfile:
    input_sample = torch.randn(1, 1, 1)
    torch.onnx.export(RNN, torch.randn(1, 1, 1), tmpfile.name)
    onnx_model = onnx.load(tmpfile.name, input_sample, export_params=True)
    os.path.isfile(tmpfile.name)


# step 4 - test
max_length = 20

def sample(category, start_letter, model):
    with torch.no_grad():
        category_tensor = ds.category_tensor(category)
        input = torch.tensor(ds.stoi[start_letter]).unsqueeze(0)
        hidden, cell = model.init_hidden(1)
        output_name = start_letter

        for i in range(max_length):
            output, (hidden, cell) = model(category_tensor, input[0], hidden, cell)
            topv, topi = output.topk(1)
            topi = topi[0][0]
            if topi == ds.stoi['EOS']:
                break
            else:
                letter = itos[topi]
                output_name += letter
            input = torch.tensor(ds.stoi[letter]).unsqueeze(0) 

        return output_name
def samples(category, start_letters, model):
    for start_letter in start_letters:
        print(sample(category, start_letter, model))
# step 5 - deploy



# https://pytorch.org/tutorials/intermediate/char_rnn_generation_tutorial.html
# https://github.com/smirzaei/pytorch-generating-names-rnn
#https://www.kaggle.com/code/aswin0821/generating-names-using-character-level-rnn
# https://tugot17.github.io/data-science-blog/rnn/tutorial/2020/09/30/Character-level-text-generation-with-RNNs.html
# https://www.youtube.com/watch?v=WujVlF_6h5A&ab_channel=AladdinPersson