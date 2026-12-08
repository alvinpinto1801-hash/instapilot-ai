
import os
from google import genai

def main():
    api_key = os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing")

    client = genai.Client(api_key=api_key)

    prompt = """
    Create one original Instagram Reel script.

    Topic: Motivation and Lifestyle

    Requirements:
    - Strong opening hook
    - Short, engaging voiceover
    - Simple everyday English
    - Useful and relatable message
    - End with a natural call to action
    - Include a caption and relevant hashtags

    Do not copy existing social media content.
    """

    response = client.interactions.create(
        model="gemini-3.8-flash",
        input=prompt
    )

    print("INSTAPILOT AI CONTENT:")
    print(response.output_text)

if __name__ == "__main__":
    main()
