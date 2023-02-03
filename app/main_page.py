import streamlit as st 
from multiapp import MultiApp
from pages import (
    home,
    predict,
    about,
    contact,
)

apps = MultiApp()

apps.add_app("Home", home.app)
apps.add_app("predict", predict.app)
apps.add_app("About", about.app)
apps.add_app("Contact", contact.app)
