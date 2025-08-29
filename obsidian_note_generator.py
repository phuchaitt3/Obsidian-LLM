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
    # sanitized = sanitized.replace(" ", "_")
    return f"{sanitized}.md"

def save_to_obsidian(content, folder_path, filename, mode='w'):
    """
    Saves or appends content to a Markdown file in the specified folder.

    Args:
        content (str): The content to be saved.
        folder_path (str): The absolute path to the Obsidian folder.
        filename (str): The name of the Markdown file.
        mode (str): 'w' for write (overwrite), 'a' for append.
    """
    if not os.path.isdir(folder_path):
        print(f"Error: The folder path '{folder_path}' does not exist.")
        return False

    file_path = os.path.join(folder_path, filename)
    try:
        with open(file_path, mode, encoding='utf-8') as f:
            f.write(content)
        if mode == 'w':
            print(f"Successfully saved new note to: {file_path}")
        else:
            print(f"Successfully appended to: {file_path}")
        return True
    except IOError as e:
        print(f"An error occurred while writing to the file: {e}")
        return False

def read_file_content(file_path):
    """
    Reads the content of a file.

    Args:
        file_path (str): The full path to the file.

    Returns:
        str: The content of the file, or None if an error occurs.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        print(f"Error: File not found at {file_path}")
        return None
    except IOError as e:
        print(f"An error occurred while reading the file: {e}")
        return None

if __name__ == '__main__':
    # --- CONFIGURATION ---
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    OBSIDIAN_FOLDER_PATH = os.getenv("OBSIDIAN_FOLDER_PATH")
    # OBSIDIAN_FOLDER_PATH = "D:\\1.git_projs\\Obsidian-LLM\\test"
    GEMINI_MODEL = os.getenv("GEMINI_MODEL")

    if GEMINI_API_KEY is None or OBSIDIAN_FOLDER_PATH is None or GEMINI_MODEL is None:
        print("Please configure .env.")
    else:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel(GEMINI_MODEL)

        user_topic = input("Enter the topic you want to learn about: ")
        if user_topic:
            markdown_filename = sanitize_filename(user_topic)
            file_path = os.path.join(OBSIDIAN_FOLDER_PATH, markdown_filename)
            
            # This prompt is defined here to be available for reconstructing chat history if needed
            initial_prompt = f"Generate a concise summary of the must-know information about '{user_topic}'. Structure the output in Markdown format. Use bold text for section titles instead of standard headings (for example, use **Key Features** instead of ## Key Features). Within your explanations, please highlight any particularly important points or key terms by making them *italic*. When bullet points are needed, please use \"@ Text\" instead of \"*   Text\", lower-level bullet points would be \"@@ Text\", even lower would be \"@@@ Text\" and so on."
            
            try:
                chat = None
                initialization_successful = False
                
                with suppress_low_level_stderr():
                    # Check if the file already exists
                    if os.path.exists(file_path):
                        print(f"File '{markdown_filename}' already exists. Loading content for context.")
                        existing_content = read_file_content(file_path)
                        if existing_content:
                            # Recreate history to provide context to the new chat session
                            history = [
                                {'role': 'user', 'parts': [initial_prompt]},
                                {'role': 'model', 'parts': [existing_content]}
                            ]
                            chat = model.start_chat(history=history)
                            initialization_successful = True
                    else:
                        # File doesn't exist, so generate the initial summary
                        print("Generating initial summary...")
                        chat = model.start_chat(history=[])
                        response = chat.send_message(initial_prompt)
                        # Only proceed if the initial save is successful
                        if save_to_obsidian(response.text, OBSIDIAN_FOLDER_PATH, markdown_filename):
                            initialization_successful = True

                # Proceed to the follow-up conversation only if the chat was initialized successfully
                if initialization_successful and chat:
                    print("\n--- You can now ask follow-up questions. ---")
                    print("Format: <number>. <copied text> - <your question>")
                    print("Press Enter with no text to exit.")

                    while True:
                        follow_up_input = input("\n> ").strip()
                        if not follow_up_input:
                            print("Exiting conversation.")
                            break

                        # Parse the user's follow-up question
                        match = re.match(r"(\d+)\.\s*(.*?)\s*(?:-\s*(.*))?$", follow_up_input)

                        if not match:
                            print("Invalid format. Please use: <number>. <copied text> - <your question>")
                            continue

                        counting_number = match.group(1)
                        copied_text = match.group(2)
                        question = match.group(3) if match.group(3) else "Explain this in more detail."


                        # Construct a new prompt for the LLM
                        follow_up_prompt = f"""
                        The user is asking a follow-up question about a specific piece of text from our previous conversation.

                        Original Text Snippet: "{copied_text}"
                        User's Question: "{question}"

                        Your tasks are:
                        1.  Generate a short, descriptive heading (3-5 words) that summarizes the user's question. Do not include the number in the heading.
                        2.  Provide a clear and detailed answer to the user's question based on the provided text snippet.
                        3.  Format your entire output as follows, with no other text before or after:

                        # [{counting_number}] <Generated Heading>
                        <Your detailed answer here>
                        """

                        print("Generating response...")
                        response = chat.send_message(follow_up_prompt)
                        formatted_answer = f"\n\n{response.text}"

                        # Append the answer to the markdown file
                        save_to_obsidian(formatted_answer, OBSIDIAN_FOLDER_PATH, markdown_filename, mode='a')

            except Exception as e:
                print(f"An error occurred: {e}")
        else:
            print("No topic entered. Exiting.")