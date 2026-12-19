import os
import ollama
from dotenv import load_dotenv

load_dotenv()

def genOllama(prompt: str) -> str:
    response = ollama.chat(
        model="qwen2.5:7b",
        messages=[{"role":"user", "content": prompt}]
    )
    return response["message"]["content"]

from groq import Groq

def genGroq(prompt: str, api_key: str) -> str:
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content

def generate(prompt: str, api_key: str = None) -> str:
    # try:
    #     return genOllama(prompt)
    # except Exception:
        key = api_key or os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to .env.")
        return genGroq(prompt, key)