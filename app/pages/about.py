import streamlit as st
# may need to put markdown outside of app()
def app():
    st.title("How this app works")

    st.markdown(
        """
        This app is built using Streamlit and PyTorch. The model is a simple RNN that takes in parents and outputs a name. The model is trained on a dataset of names from
        the Social Security Administration. 

        For MLOps considerations, the model and app are containerized and deployed via GCP Cloud Run. We utilize MLFlow to track model performance and to deploy the model.

        For more information on the model architecture and app architecture, please see the diagrams below.
        """
    )

    st.subheader("Model Architecture")
    st.image("img/model_architecture.png")

    st.subheader("App Architecture")
    st.image("img/app_architecture.png")