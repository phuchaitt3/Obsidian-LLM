import google.generativeai as genai
import os
import re
from dotenv import load_dotenv
import sys
from contextlib import contextmanager

load_dotenv()

@contextmanager
def suppress_low_level_stderr():
    """
    A context manager to temporarily suppress low-level C++ warnings
    by redirecting the stderr file descriptor.
    """
    # This is the file descriptor for stderr (standard error)
    stderr_fileno = sys.stderr.fileno()

    # Save a copy of the original stderr file descriptor
    original_stderr_fileno = os.dup(stderr_fileno)

    # Open the null device, which discards anything written to it
    devnull_fileno = os.open(os.devnull, os.O_WRONLY)

    try:
        # Redirect the stderr file descriptor to the null device
        os.dup2(devnull_fileno, stderr_fileno)
        yield
    finally:
        # Always restore the original stderr file descriptor, even if an error occurs
        os.dup2(original_stderr_fileno, stderr_fileno)
        # Close the file descriptors we opened
        os.close(original_stderr_fileno)
        os.close(devnull_fileno)

def generate_must_know_info(topic, api_key):
    """
    Generates must-know information about a given topic using the Gemini API.

    Args:
        topic (str): The topic to generate information about.
        api_key (str): Your Gemini API key.

    Returns:
        str: The generated text from the Gemini API.
    """
    try:
        with suppress_low_level_stderr():
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel(GEMINI_MODEL)
            prompt = f"Generate a concise summary of the must-know information about '{topic}'. Structure the output in Markdown format. Use bold text for section titles instead of standard headings (for example, use **Key Features** instead of ## Key Features). Within your explanations, please highlight any particularly important points or key terms by making them *italic*. When bullet points are needed, please use \"@ Text\" instead of \"*   Text\", lower-level bullet points would be \"@@ Text\", even lower would be \"@@@ Text\" and so on."
            response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"An error occurred: {e}"

def sanitize_filename(topic):
    """
    Sanitizes the topic to create a valid filename.

    Args:
        topic (str): The topic to be used as a filename.

    Returns:
        str: A sanitized filename.
    """
    # Remove invalid characters for filenames
    sanitized = re.sub(r'[\\/*?:"<>|]', "", topic)
    # Replace spaces with underscores
    sanitized = sanitized.replace(" ", "_")
    return f"{sanitized}.md"

def save_to_obsidian(content, folder_path, filename):
    """
    Saves the given content to a Markdown file in the specified folder.

    Args:
        content (str): The content to be saved.
        folder_path (str): The absolute path to the Obsidian folder.
        filename (str): The name of the Markdown file.
    """
    if not os.path.isdir(folder_path):
        print(f"Error: The folder path '{folder_path}' does not exist.")
        return

    file_path = os.path.join(folder_path, filename)
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Successfully saved the information to: {file_path}")
    except IOError as e:
        print(f"An error occurred while writing to the file: {e}")

if __name__ == '__main__':
    # --- CONFIGURATION ---
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    # OBSIDIAN_FOLDER_PATH = os.getenv("OBSIDIAN_FOLDER_PATH")
    OBSIDIAN_FOLDER_PATH = "D:\\1.git_projs\\Obsidian-LLM\\test"
    GEMINI_MODEL = os.getenv("GEMINI_MODEL")

    if GEMINI_API_KEY is None or OBSIDIAN_FOLDER_PATH is None:
        print("Please configure your GEMINI_API_KEY and OBSIDIAN_FOLDER_PATH in the script.")
    else:
        user_topic = input("Enter the topic you want to learn about: ")
        if user_topic:
            print(f"Generating information for '{user_topic}'...")
            generated_info = generate_must_know_info(user_topic, GEMINI_API_KEY)

            if "An error occurred" not in generated_info:
                markdown_filename = sanitize_filename(user_topic)
                save_to_obsidian(generated_info, OBSIDIAN_FOLDER_PATH, markdown_filename)
            else:
                print(generated_info)
        else:
            print("No topic entered. Exiting.")