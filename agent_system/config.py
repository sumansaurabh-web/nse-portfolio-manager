import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

# 1. Initialize ChatOpenAI pointing to local Ollama qwen2.5:3b endpoint
llm = ChatOpenAI(
    model="qwen2.5:3b",
    temperature=0.0
)
