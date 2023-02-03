import streamlit as st
# may need to put markdown outside of app()
def app():
    st.title("Streamlit App for Generating Names with PyTorch")

    st.markdown(
        """
        This multi-page web app takes the input of the parents name, date the child is born, gender and outputs the name of the child. 

        This is a work in progress so please provide feedback as things come up. It is largely made for fun but if you have any suggestions please let me know.
        """
    )

    st.subheader("Data Sources")
    st.markdown(
        """
        - [Social Security Administration](https://www.ssa.gov/oact/babynames/limits.html)

    """
    )

    st.subheader("What is in this app?")
    st.markdown(
        """
        - visualizations of popularity of names
        - log summarizations
        - container scans for security
        - fedramp environment logs
        """
    )

    st.header("Don't see what you are looking for?")
    st.markdown(
        """
        You can either make a request for a particular demo via this [page](http://localhost:8501/?page=Demo+request) or reach out to me on [LinkedIn](https://www.linkedin.com/in/robert-lee-5b5b2b1a1/).
        """
    )