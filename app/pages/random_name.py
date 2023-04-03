# create our model - will move this to something else later 
import streamlit as st 
import markovify
import pickle
import os

current_directory = os.getcwd()
print(f"Current working directory: {current_directory}")

# create our model - will move this to something else later 
def generate_name(gender):
    #import markovify

#    take out first column where second column is M 
    if gender == "female":
        # load pickle file
        model = load_model("./pages/female_model.pkl")
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
    else:
        # load pickle file
        model = load_model("./pages/male_model.pkl")
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)

def load_model(model_name):
    with open(model_name, 'rb') as f:
        model = pickle.load(f)
    return model

st.title("Generate a Random Name: ")

# Get user input for gender
gender = st.selectbox("Select a gender", ["male", "female"])
if st.button("Generate a name"):
    result = generate_name(gender)
    st.success("The generated name is: " + result)
# Generate and display a name
#name = generate_name(gender)

st.markdown("Generate a random name based on the US Census Data. \
This model is more likely to generate names that are spinoffs of names in the US. \
So the names are nonsenical and seem like something made up (which they kind of actually are).")

