# AI Website Chatbot

An AI-powered **GenAI Website Chatbot** built with **Python**, **Google Gemini API (`google-genai`)**, **BeautifulSoup**, and **Streamlit**. Enter any public website URL, extract and clean its content, and ask questions grounded strictly in what is on that page—with multi-turn conversation memory.

## Features

- **Website Content Extraction**: Validates URLs, respects `robots.txt`, enforces download size and content-type limits, and extracts clean readable text with `BeautifulSoup`.
- **Grounded Gemini Q&A**: Uses the official `google-genai` Python SDK (`gemini-2.5-flash` by default) to answer questions strictly from the extracted website content.
- **No Hallucinations by Design**: Clearly informs the user when requested information is unavailable on the website instead of guessing.
- **Conversation History**: Supports follow-up questions with multi-turn chat memory.
- **Switch Websites Anytime**: Enter a new URL and click **Analyze Website** to switch context cleanly, or use **Clear Chat** to reset the conversation.
- **Responsive Streamlit UI**: Includes loading spinners, active website metrics, extracted text preview, and clear error messages.

## Project Structure

```text
.
├── app.py              # Streamlit web interface and chat session flow
├── website_loader.py   # URL validation, robots.txt check, HTML fetch & BeautifulSoup cleaning
├── chatbot.py          # Google Gemini API client, grounded prompting & chat history
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── .gitignore          # Git ignore rules (protects .env and caches)
└── README.md           # Documentation and setup instructions
```

## Prerequisites

- Python 3.10 or higher
- A Google Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

## Installation

1. **Navigate to the project directory**:
   ```bash
   cd "website chatbot"
   ```

2. **Create and activate a virtual environment** (recommended):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # macOS / Linux
   # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure your Gemini API key**:
   ```bash
   cp .env.example .env
   ```
   Open `.env` and replace `your_gemini_api_key_here` with your actual `GEMINI_API_KEY`:
   ```env
   GEMINI_API_KEY=your_actual_api_key
   ```

## Run the Application

```bash
streamlit run app.py
```

Streamlit will start a local server and print the URL (usually `http://localhost:8501`).

## Usage

1. Enter a public website URL (e.g., `https://example.com`) and click **Analyze Website**.
2. Wait for the app to verify `robots.txt`, fetch the page, and extract readable text.
3. Ask questions in the chat box at the bottom, including follow-up questions.
4. Click **Clear Chat** to reset the conversation, or enter a different URL and click **Analyze Website** to analyze another site.

## Notes & Limitations

- Only static/server-rendered HTML content is extracted; websites that rely entirely on client-side JavaScript rendering may return insufficient text.
- Websites that disallow automated access via `robots.txt` or return HTTP `401`/`403`/`429` are respected and blocked with a clear error message.
- Downloaded HTML is capped at 2 MB and extracted text is capped at 50,000 characters to stay within safe memory and context limits.
