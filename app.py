"""
ShieldLab - commercial Streamlit application entry point.

All calculations remain in ``shieldlab``. This entry page is the product home:
it introduces the workspaces and links to Barrier Assessment, Room Designer and
Draw & Survey, which live under ``pages/``.
"""

import os
import sys

# Make the shieldlab package importable when Streamlit runs this file directly.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import streamlit as st

from ui import home
from ui import i18n


st.set_page_config(
    page_title=f"{i18n.t('home')} | ShieldLab",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="auto",
)


if __name__ == "__main__":
    home.render()
