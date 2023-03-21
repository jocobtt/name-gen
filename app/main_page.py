import streamlit as st 

st.set_page_config(
    page_title="Name Generator",
    page_icon=":baby:",
)

st.title("Streamlit App for Generating Baby Names")
st.sidebar.success("Select a page from the sidebar.")

st.markdown(
        """
        This multi-page web app that takes the input of the parents name(s), gender and outputs a suggested name of the child. 

        This is a work in progress so please provide feedback as things come up. It is largely made for fun but if you have any suggestions please let me know.
        """
    )

st.subheader("Data Sources")
st.markdown(
        """
        I used this data source [Social Security Administration](https://www.ssa.gov/oact/babynames/limits.html).
        And then did a little bit of cleaning up to get into it's current state. Namely adding column values and combining the data from the different years spanning back to 1980.
        After that I pushed the data to huggingface dataset library [here](https://huggingface.co/jbrazzy/baby_names).
    """
)

st.subheader("What is in this app?")
st.markdown(
        """
        - visualizations of popularity of names
        - random name generation using markov chains
        - name generatation using a custom trained RNN
        - name generation using BERT
        - MLFlow tracking of model performance
        """
)

st.header("Don't see what you are looking for?")
st.markdown(
        """
        You can either make a request for a particular demo via this [page](http://localhost:8501/?page=Demo+request) or reach out to me on [LinkedIn](https://www.linkedin.com/in/jacob-braswell).
        """
)

