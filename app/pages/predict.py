import streamlit as st 
import torch 

# load in our name corpus of names 
with open('data/names.txt') as f:
    names = f.read().split('\n')

# create our model - will move this to something else later 
def generate_name(gender, parent_name, parent_name2, birth_date):
    if gender == "male":
        return torch.random.generator.choice(male_names)
    elif gender == "female":
        return torch.random.generator.choice(female_names)
    else:
        return "Invalid gender"

def app():
    st.title("Name Generator: Input the following fields to generate a name")

    # Get user input for gender
    gender = st.selectbox("Select a gender", ["male", "female"])

    # Generate and display a name
    name = generate_name(gender, parent_name, parent_name2, birth_date)
    st.write("Your generated name is:", name)