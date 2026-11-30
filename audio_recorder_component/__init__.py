import os
import streamlit.components.v1 as components

# Points to the folder containing index.html
_component_dir = os.path.dirname(os.path.abspath(__file__))
_audio_recorder_func = components.declare_component(
    "smart_audio_recorder",
    path=_component_dir
)

def smart_audio_recorder(lang: str = "id", key: str = "smart_audio_recorder"):
    """
    Renders a custom HTML5/JS audio recorder with:
    - Start recording
    - Pause recording (yellow/amber)
    - Resume recording (cyan/blue)
    - Stop recording (red, with generous gap from pause button to prevent accidental misclicks)
    - Audio preview player
    - Base64 audio return for Streamlit & Gemini
    """
    return _audio_recorder_func(lang=lang, key=key, default=None)
