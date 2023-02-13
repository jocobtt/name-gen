"""import pandas as pd 
import numpy as np 
import tensorflow as tf 
import time 
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense
from tensorflow.keras.layers import LSTM
from tensorflow.keras.optimizers import RMSprop
import numpy as np 
import random
import os 


# name dataset load 

def define_model(latent_dim, maxlen, num_chars, dropout_rate, learning_rate):
    # define our model 
    model = Sequential()
    model.add(LSTM(latent_dim, input_shape=(maxlen, num_chars),
        recurrent_dropout = dropout_rate))
    model.add(Dense(num_chars, activation='softmax'))

    optimizer = RMSprop(lr=learning_rate)
    model.compile(loss='categorical_crossentropy', optimizer=optimizer)

    model.summary()
"""
# https://pytorch.org/tutorials/intermediate/char_rnn_generation_tutorial.html
# https://github.com/smirzaei/pytorch-generating-names-rnn
#https://www.kaggle.com/code/aswin0821/generating-names-using-character-level-rnn