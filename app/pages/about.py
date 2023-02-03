import streamlit as st
# may need to put markdown outside of app()
def app():
    st.title("How this app works")

    st.markdown(
        """

        """
    )

    st.subheader("Model Architecture")
    st.image("images/model_architecture.png")

    st.subheader("App Architecture")
    st.image("images/app_architecture.png")