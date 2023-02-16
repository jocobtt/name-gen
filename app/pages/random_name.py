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
    if gender == "female":
        model = markovify.Text(female_names.Names.tolist(), state_size=2)
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)
    else:
        model = markovify.Text(male_names.Names.tolist(), state_size=2)
        return model.make_short_sentence(max_chars=25, test_output=False, tries = 100)


st.title("Generate a Utah Worthy Name: ")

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

