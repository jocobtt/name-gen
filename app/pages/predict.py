import streamlit as st 
import pandas as pd
import markovify


# create our model - will move this to something else later 
def generate_name(gender):
    df = pd.read_table("/Users/jabras/Downloads/names/yob2015.txt", header=None, sep = ",")

    df = df.rename(columns = {df.columns[0]: "Names", df.columns[1]: "Sex", df.columns[2]: "Count"})


#    take out first column where second column is M 
    male_names = df[df["Sex"] == "M"]
    female_names = df[df["Sex"] == "F"]
    if gender == "F":
        model = markovify.Text(female_names.Names.tolist(), state_size=2)
        return model.make_short_sentences(max_chars=25, test_output=False, tries = 100)
    else:
        model = markovify.Text(male_names.Names.tolist(), state_size=2)
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)


def app():
    st.title("Name Generator: Input the following fields to generate a name")

    # Get user input for gender
    gender = st.selectbox("Select a gender", ["male", "female"])

    # Generate and display a name
    name = generate_name(gender)
    st.write("Your generated name is:", name)