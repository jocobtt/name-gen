"""import torch
import torch.nn as nn
import torch.optim as optim
import mlflow
import pymc4 as pm
import numpy as np 

# names dataset load 
from nltk.corpus import names
# # https://data.chhs.ca.gov/dataset/most-popular-baby-names-2005-current
# https://www.kaggle.com/datasets/kaggle/us-baby-names?select=NationalNames.csv
# https://data.world/datasets/baby-names

male_names = names.words("male.txt")
female_names = names.words("female.txt")

# Step 3: Create a neural network model
@pm.model
def name_generator(): # gender, parent_name, parent_name2, birth_date:
    transition_matrix = pm.Dirichlet("transition_matrix", a=np.ones((26, 26)), shape=(26, 26))
    initial_probs = pm.Dirichlet("initial_probs", a=np.ones(26), shape=(26))
    current_state = pm.Categorical("current_state", p=initial_probs)
    name = ""
    for i in range(10): #max length of the name
        name += chr(current_state + ord('a'))
        current_state = pm.Categorical("current_state_{}".format(i), p=transition_matrix[current_state])
    return name

# Step 4: Use MLflow to track the performance of your model
with mlflow.start_run():
    # Define the hyperparameters
    input_size = len(char_set)
    hidden_size = 100
    output_size = len(char_set)
    model = name_generator(input_size, hidden_size, output_size)
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.Adam(model.parameters(), lr=0.01)

    # Train the model
    for epoch in range(num_epochs):
        # Track the performance using MLflow
        mlflow.log_metric("epoch", epoch)
        mlflow.log_metric("loss", loss)
        ...
        
# Step 5: Generate new names
def generate_name(model, start_string):


# Step 6: Package the model and dependencies as a python function

def generate_name_func(start_string: str)-> str:
    # Load the model, char_to_ix, ix_to_char, criterion, optimizer from MLflow
    run_id = mlflow.search_runs(experiment_id=experiment_id, filter_string=f"tags.start_string='{start_string}'")[0].info.run_id
    with mlflow.start_run(run_id=run_id):
        model = mlflow.pytorch.load_model("model")
        char_to_ix = mlflow.pytorch.load_param("char_to_ix")
        ix_to_char = mlflow.pytorch.load_param("ix_to_char")
    return generate_name(model, start_string)
"""
