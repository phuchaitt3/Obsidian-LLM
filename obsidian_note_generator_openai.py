import openai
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
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OBSIDIAN_FOLDER_PATH = os.getenv("OBSIDIAN_FOLDER_PATH")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL")

    if OPENAI_API_KEY is None or OBSIDIAN_FOLDER_PATH is None or OPENAI_MODEL is None:
        print("Please configure .env.")
    else:
        openai.api_key = OPENAI_API_KEY

        user_topic = input("Enter the topic you want to learn about: ")
        if user_topic:
            markdown_filename = sanitize_filename(user_topic)
            file_path = os.path.join(OBSIDIAN_FOLDER_PATH, markdown_filename)
            
            # This prompt is defined here to be available for reconstructing chat history if needed
            initial_prompt = f"""Generate a concise summary of the must-know information about '{user_topic}'. 
            Structure the output in Markdown format. Use bold text for section titles instead of standard headings 
            (for example, use **Key Features** instead of ## Key Features). Within your explanations, 
            please highlight any particularly important points or key terms by making them *italic*. 
            """
            # When bullet points are needed, please use \"@ Text\" instead of \"*   Text\", lower-level bullet points 
            # would be \"@@ Text\", even lower would be \"@@@ Text\" and so on.

            try:
                chat = None
                initialization_successful = False
                
                with suppress_low_level_stderr():
                    # Check if the file already exists
                    if os.path.exists(file_path):
                        print(f"File '{markdown_filename}' already exists. Loading content for context.")
                        existing_content = read_file_content(file_path)
                        if existing_content:
                            # Recreate history in OpenAI's format
                            chat_history = [
                                {"role": "user", "content": initial_prompt},
                                {"role": "assistant", "content": existing_content}
                            ]
                            # The chat object is no longer used; you'll pass chat_history directly.
                            initialization_successful = True
                    else:
                        # File doesn't exist, so generate the initial summary
                        print("Generating initial summary...")
                        chat_history = [{"role": "user", "content": initial_prompt}]
                        response = openai.ChatCompletion.create(
                            model=OPENAI_MODEL,
                            messages=chat_history
                        )
                        response_text = response.choices[0].message.content
                        # Add the assistant's response to the history for context in follow-up questions
                        chat_history.append({"role": "assistant", "content": response_text})
                        # Only proceed if the initial save is successful
                        if save_to_obsidian(response_text, OBSIDIAN_FOLDER_PATH, markdown_filename):
                            initialization_successful = True

                # Proceed to the follow-up conversation
                if initialization_successful:
                    print("\n--- You can now ask follow-up questions. ---")
                    print("\nTwo ways to ask:")
                    print("1. For specific text: <number>. <copied text> => <your question>")
                    print("2. For a general topic question: Just type your question.")
                    print("\nPress Enter with no text to exit.")

                    while True:
                        follow_up_input = input("\n> ").strip()
                        if not follow_up_input:
                            print("Exiting conversation.")
                            break

                        # Mode 1: Specific question about a piece of text
                        specific_match = re.match(r"(\d+)\.\s*(.*?)\s*=>\s*(.*)$", follow_up_input)
                        
                        if specific_match:
                            counting_number = specific_match.group(1)
                            copied_text = specific_match.group(2).strip()
                            question = specific_match.group(3).strip() if specific_match.group(3) else "Explain this in more detail."
                            
                            follow_up_prompt = f"""
                            The user is asking for more detail on a specific text snippet from our conversation.

                            Original Text Snippet: "{copied_text}"
                            User's Question: "{question}"

                            Your tasks:
                            1. Generate a short, descriptive heading (3-5 words) that summarizes the user's question.
                            2. Provide a clear and detailed answer.
                            3. Format your entire output as follows:

                            # [{counting_number}] <Generated Heading>
                            <Your detailed answer here>
                            """
                        else:
                            # Mode 2: General question about the topic
                            question = follow_up_input
                            
                            follow_up_prompt = f"""
                            The user is asking a follow-up question about the main topic ({user_topic}).

                            User's Question: "{question}"

                            Your tasks:
                            1. Generate a short, descriptive heading (3-5 words) that summarizes the question.
                            2. Provide a clear and detailed answer to the user's question.
                            3. Format the output as a new section with a Markdown heading, like this:

                            # <Generated Heading>
                            <Your detailed answer here>
                            """

                        print("Generating response...")
                        # Append the new user message to the history
                        chat_history.append({"role": "user", "content": follow_up_prompt})
                        response = openai.chat.completions.create(
                            model=OPENAI_MODEL,
                            messages=chat_history
                        )
                        response_text = response.choices[0].message.content
                        # Also append the new assistant response to the history
                        chat_history.append({"role": "assistant", "content": response_text})

                        formatted_answer = f"\n\n{response_text}"

                        # Append the answer to the markdown file
                        save_to_obsidian(formatted_answer, OBSIDIAN_FOLDER_PATH, markdown_filename, mode='a')

            except Exception as e:
                print(f"An error occurred: {e}")
        else:
            print("No topic entered. Exiting.")