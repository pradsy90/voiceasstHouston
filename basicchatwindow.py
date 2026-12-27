import sys
import time
import streamlit as st

TRANSCRIPT_PATH = None
for arg in sys.argv:
    if arg.startswith("--transcriptfile="):
        TRANSCRIPT_PATH = arg.split("=", 1)[1]

st.set_page_config(page_title="Hey Julie - Live Transcript", layout="wide")
st.title("🧠 Hey Julie - Live Chat & Timer")

if not TRANSCRIPT_PATH:
    st.error("❌ No transcript file was passed in.")
    st.stop()

if "start_time" not in st.session_state:
    st.session_state.start_time = time.time()


def read_transcript():
    for encoding in ("utf-8", "latin-1"):
        try:
            with open(TRANSCRIPT_PATH, "r", encoding=encoding) as f:
                return f.read()
        except FileNotFoundError:
            return ""
        except UnicodeDecodeError:
            continue
        except Exception as e:
            return f"⚠️ Error reading transcript: {e}"
    return ""


@st.fragment(run_every=2)
def live_view():
    elapsed = int(time.time() - st.session_state.start_time)
    data = read_transcript().strip() or "📭 No data yet..."

    col1, col2 = st.columns([1, 3])
    with col1:
        st.markdown("⏳ **Elapsed Time**")
        st.metric("Seconds", value=elapsed)
    with col2:
        st.markdown("💬 **Live Chat Transcript**")
        # The key changes with the content, so the box always shows the newest text
        st.text_area("Transcript Log", value=data, height=600, key=f"transcript_{hash(data)}")


live_view()