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
        - [Social Security Administration](https://www.ssa.gov/oact/babynames/limits.html)
        - [Kaggle](https://www.kaggle.com/kaggle/us-baby-names)

    """
)

st.subheader("What is in this app?")
st.markdown(
        """
        - visualizations of popularity of names
        - name generatation using RNNs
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

