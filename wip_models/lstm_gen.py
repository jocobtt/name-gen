import pandas as pd 
import numpy as np 
import tensorflow as tf 
import time 
import datasets
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense
from tensorflow.keras.layers import LSTM
from tensorflow.keras.optimizers import RMSprop
from tensorflow.keras.layers import Embedding
import numpy as np 
import spacey
import random
import os 


# name dataset load - from huggingface datasets
dataset = datasets.load_dataset('jbrazzy/baby_names', split='train')
# convert to pandas 
df = dataset.to_pandas()

# create embeddings for names to be handled by our model - in spacey
def create_embeddings(df):
    

def define_model(latent_dim, maxlen, num_chars, dropout_rate, learning_rate, command):
    # define our model 
    model = Sequential()
    model.add(Embedding(latent_dim, input_shape=(maxlen, num_chars)))
    model.add(LSTM(latent_dim, input_shape=(maxlen, num_chars),
        recurrent_dropout = dropout_rate))
    model.add(Dense(num_chars, activation='softmax'))

    optimizer = RMSprop(lr=learning_rate)
    model.compile(loss='categorical_crossentropy', optimizer=optimizer)

    model.summary()

    # now fit the model and save it 
    if command == "load_model":
        model.load_weights(model_path)
    else:
        history = model.fit(x, y, batch_size=batch_size, epochs=epochs)
        model.save_weights(model_path)

    if command == "store_model":
        model.save(model_path)
    return [model_path, model]

# https://pytorch.org/tutorials/intermediate/char_rnn_generation_tutorial.html
# https://github.com/smirzaei/pytorch-generating-names-rnn
#https://www.kaggle.com/code/aswin0821/generating-names-using-character-level-rnn