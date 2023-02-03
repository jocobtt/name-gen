import streamlit as st
# may need to put markdown outside of app()
def app():
    st.title("Contact Information")

    st.markdown(
        """
        Feel free to reach out if you have any questions or concerns about the app. Thanks!
        """
    )

    st.subheader("Email")
    st.markdown(
        """
        jacob.braswell00@gmail.com
    """
    )