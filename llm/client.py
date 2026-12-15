import ollama

def genOllama(prompt: str) -> str:
    response = ollama.chat(
        model="qwen2.5:7b",
        messages=[{"role":"user", "content": prompt}]
    )
    return response["message"]["content "]

from groq import Groq

def genGroq(prompt: str, api_key: str) -> str:
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content

def generate(prompt: str, api_key: str = None) -> str:
    try:
        return genOllama(prompt)
    except Exception:
        return genGroq(prompt, api_key)

