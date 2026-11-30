# 🌐 GenAI Website Chatbot

An AI-powered website chatbot built with **Python, Streamlit, and Google Gemini API**. It extracts website content and allows users to ask questions and get AI-generated answers based on the webpage.

## ✨ Features
- Extracts and processes website content.
- Answers questions using Google Gemini API.
- Supports follow-up questions with chat history.
- Allows switching between websites.
- Includes URL validation and content limits.

## 🛠️ Tech Stack
- Python
- Streamlit
- Google Gemini API
- BeautifulSoup
- Requests

## ⚙️ Setup

```bash
git clone https://github.com/pallavibhandari07/website-chatbot.git
cd genai-website-chatbot

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file and add your Gemini API key:

```env
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-3.8-flash
```

## ▶️ Run

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

## 👩‍💻 Author
**Pallavi Bhandari**  
[GitHub](https://github.com/pallavibhandari07)