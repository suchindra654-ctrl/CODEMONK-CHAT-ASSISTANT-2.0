
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
import os

load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")
model_name = os.getenv("GEMINI_MODEL")

if not api_key:
    raise ValueError("GOOGLE_API_KEY missing in .env")

print("Testing Gemini connection...")
print("Model:", model_name)

llm = ChatGoogleGenerativeAI(
    model=model_name,
    google_api_key=api_key
)

response = llm.invoke(
    "Explain what a SQL database is in two sentences."
)

print("\nGemini Response:")
print(response.content)
