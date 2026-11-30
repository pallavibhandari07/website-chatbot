"""Streamlit UI for the AI Website Chatbot."""

import streamlit as st

from chatbot import ChatbotAPIError, ChatbotConfigError, WebsiteChatbot, get_api_key
from website_loader import MAX_EXTRACTED_CHARS, WebsiteContent, WebsiteLoaderError, load_website

st.set_page_config(
    page_title="AI Website Chatbot",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded",
)


def init_session_state() -> None:
    """Initialize required Streamlit session state keys."""
    if "website" not in st.session_state:
        st.session_state.website = None
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "url_input" not in st.session_state:
        st.session_state.url_input = ""
    if "last_error" not in st.session_state:
        st.session_state.last_error = None


def check_api_configuration() -> tuple[bool, str | None]:
    """Check whether GEMINI_API_KEY is configured without exposing its value."""
    try:
        get_api_key()
        return True, None
    except ChatbotConfigError as exc:
        return False, str(exc)


def render_sidebar(website: WebsiteContent | None, api_ok: bool, api_error: str | None) -> None:
    """Render sidebar with API status, analyzed website details, and usage tips."""
    with st.sidebar:
        st.header("Website Details")

        if api_ok:
            st.success("Gemini API key configured", icon="✅")
        else:
            st.error(api_error or "Gemini API key missing.", icon="🔑")

        st.divider()

        if website is None:
            st.info(
                "No website analyzed yet. Enter a URL on the main screen and click "
                "**Analyze Website** to get started."
            )
        else:
            st.subheader(website.title)
            st.caption(f"Source: {website.final_url}")
            if website.description:
                st.write(website.description)

            col_a, col_b = st.columns(2)
            col_a.metric("Characters", f"{website.char_count:,}")
            col_b.metric("Chat Turns", len(st.session_state.messages) // 2)

            if website.was_truncated:
                st.warning(
                    f"Page content exceeded {MAX_EXTRACTED_CHARS:,} characters and was "
                    "trimmed to fit within safe limits."
                )

            with st.expander("Preview Extracted Text", expanded=False):
                preview_limit = 3000
                preview = website.text[:preview_limit]
                if len(website.text) > preview_limit:
                    preview += "\n\n... [preview truncated]"
                st.text(preview)

        st.divider()
        st.markdown(
            """
            **How it works**
            1. Enter a public website URL and click **Analyze Website**.
            2. The app checks `robots.txt`, fetches the page, and cleans the text.
            3. Ask questions grounded strictly in that website's content.
            4. Enter a new URL anytime to switch websites.
            """
        )


def handle_analyze_website(raw_url: str) -> None:
    """Fetch, clean, and store website content in session state."""
    st.session_state.last_error = None
    with st.spinner("Checking robots.txt and analyzing website content..."):
        try:
            content = load_website(raw_url)
        except WebsiteLoaderError as exc:
            st.session_state.last_error = str(exc)
            return

    st.session_state.website = content
    st.session_state.messages = []
    st.session_state.url_input = content.final_url


def main() -> None:
    """Render the main AI Website Chatbot interface."""
    init_session_state()
    api_ok, api_error = check_api_configuration()

    st.title("🌐 AI Website Chatbot")
    st.caption(
        "Ask questions about any public website using Google Gemini — answers are strictly "
        "grounded in the extracted page content."
    )

    with st.form("website_form", clear_on_submit=False):
        url_col, analyze_col, clear_col = st.columns([5, 1.5, 1.2], vertical_alignment="bottom")
        with url_col:
            url_value = st.text_input(
                "Website URL",
                value=st.session_state.url_input,
                placeholder="https://example.com",
                help="Enter a public http:// or https:// website URL to analyze.",
            )
        with analyze_col:
            analyze_clicked = st.form_submit_button(
                "Analyze Website",
                type="primary",
                use_container_width=True,
            )
        with clear_col:
            clear_clicked = st.form_submit_button(
                "Clear Chat",
                use_container_width=True,
            )

    if analyze_clicked:
        st.session_state.url_input = url_value
        handle_analyze_website(url_value)

    if clear_clicked:
        st.session_state.messages = []
        st.session_state.last_error = None
        st.rerun()

    if st.session_state.last_error:
        st.error(st.session_state.last_error, icon="⚠️")

    website: WebsiteContent | None = st.session_state.website
    render_sidebar(website, api_ok, api_error)

    if website is not None:
        st.success(
            f"Active website: **{website.title}** ({website.final_url}) — "
            f"{website.char_count:,} characters ready for Q&A.",
            icon="📄",
        )
    else:
        st.info(
            "Enter a website URL above and click **Analyze Website** to start chatting.",
            icon="💡",
        )

    # Render conversation history.
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Chat input for user questions.
    prompt = st.chat_input(
        placeholder=(
            "Ask a question about this website..."
            if website is not None
            else "Analyze a website above first to enable chat..."
        ),
        disabled=website is None,
    )

    if prompt and website is not None:
        if not api_ok:
            st.error(api_error or "Please configure GEMINI_API_KEY in .env first.", icon="🔑")
            return

        prior_history = list(st.session_state.messages)

        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Generating answer from website content..."):
                try:
                    bot = WebsiteChatbot(website=website)
                    answer = bot.ask(prompt, history=prior_history)
                except (ChatbotConfigError, ChatbotAPIError) as exc:
                    st.error(str(exc), icon="⚠️")
                    return

            st.markdown(answer)

        st.session_state.messages.append({"role": "user", "content": prompt})
        st.session_state.messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
