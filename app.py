import base64
import json
import os
import random
import re
import urllib.parse
import uuid
import requests
import streamlit as st
import streamlit.components.v1 as components

# --- SAYFA AYARLARI ---
st.set_page_config(
    page_title="Yiğit AI Premium",
    page_icon="💎",
    layout="wide",
)

# --- OPENROUTER API KEY ---
api_key = st.secrets.get("OPENROUTER_API_KEY", "")

# --- GİZLİ MODEL EŞLEMESİ (ARAYÜZDE AÇIK AD YAZILMAZ) ---
MODEL_REGISTRY = {
    "AI explorer 1": [
        "qwen/qwen-2.5-72b-instruct:free",
        "qwen/qwen-2.5-7b-instruct:free",
        "openrouter/free",
    ],
    "Yiğit Bling 1": [
        "meta-llama/llama-3.3-70b-instruct:free",
        "meta-llama/llama-3.2-11b-vision-instruct:free",
        "openrouter/free",
    ],
}

# --- OTOMATİK SOHBET VE TERCİH KAYIT DOSYALARI ---
SAVE_DIR = "saved_chats"
os.makedirs(SAVE_DIR, exist_ok=True)
STORE_FILE = os.path.join(SAVE_DIR, "yigit_ai_sessions.json")
PREFS_FILE = os.path.join(SAVE_DIR, "ui_prefs.json")


def load_prefs():
    if not os.path.exists(PREFS_FILE):
        return {"hide_whats_new": False}
    try:
        with open(PREFS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"hide_whats_new": False}


def save_prefs(prefs):
    try:
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_store():
    if not os.path.exists(STORE_FILE):
        return {}
    try:
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def save_store(store_data):
    try:
        tmp_file = f"{STORE_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(store_data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, STORE_FILE)
    except Exception as e:
        st.warning(f"Otomatik kayıt sırasında uyarı: {e}")


def extract_text(content):
    if isinstance(content, dict):
        return str(content.get("text", ""))
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            p.get("text", "")
            for p in content
            if isinstance(p, dict) and p.get("type") == "text"
        ]
        return "\n".join(t for t in parts if t)
    return str(content)


def build_api_messages(system_prompt, messages, limit=12):
    api_msgs = [{"role": "system", "content": system_prompt}]
    for m in messages[-limit:]:
        role = m.get("role", "user")
        if role not in ("user", "assistant"):
            continue
        content = m.get("content", "")
        if isinstance(content, dict):
            content = content.get("text", "")
        api_msgs.append({"role": role, "content": content})
    return api_msgs


def render_voice_controls(text_to_read, key_salt, auto_play=False):
    clean_text = re.sub(r"[*_#`~>-]", " ", str(text_to_read or ""))
    clean_text = re.sub(r"\s+", " ", clean_text).strip()[:1800]
    if not clean_text:
        return
    js_text = json.dumps(clean_text, ensure_ascii=False)
    auto_script = (
        f"window.addEventListener('load', () => {{ setTimeout(() => speak_{key_salt}(), 250); }}, {{ once: true }});"
        if auto_play
        else ""
    )
    html = f"""
    <div style="margin-top: 6px; display: flex; gap: 6px; align-items: center;">
        <button onclick="speak_{key_salt}()" style="background:#262b36;color:#fff;border:1px solid #444;padding:5px 10px;border-radius:6px;cursor:pointer;font-size:12px;">🔊 Sesli Konuş</button>
        <button onclick="stop_{key_salt}()" style="background:#3a3f4b;color:#fff;border:1px solid #555;padding:5px 10px;border-radius:6px;cursor:pointer;font-size:12px;">⏹️ Durdur</button>
    </div>
    <script>
        function speak_{key_salt}() {{
            if (!('speechSynthesis' in window)) return;
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance({js_text});
            u.lang = 'tr-TR';
            u.rate = 1.0;
            window.speechSynthesis.speak(u);
        }}
        function stop_{key_salt}() {{
            if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        }}
        {auto_script}
    </script>
    """
    components.html(html, height=44)


def render_mic_input():
    html = """
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:4px 0 10px 0;">
        <button id="micBtn" type="button" onclick="startMic()" style="background:#1f3a5f;color:#fff;border:1px solid #3b82f6;padding:6px 12px;border-radius:8px;cursor:pointer;font-size:13px;">🎤 Sesle Yazdır</button>
        <span id="micStatus" style="font-size:12px;color:#9aa0a6;">Hazır</span>
        <input id="micOut" type="text" readonly placeholder="Konuştukların burada görünür..." style="flex:1;min-width:220px;background:#141821;color:#e5e7eb;border:1px solid #334155;border-radius:8px;padding:6px 10px;font-size:13px;" />
        <button type="button" onclick="copyMic()" style="background:#262b36;color:#fff;border:1px solid #444;padding:6px 10px;border-radius:8px;cursor:pointer;font-size:12px;">Kopyala</button>
    </div>
    <script>
        function startMic() {
            const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
            const stEl = document.getElementById("micStatus");
            const outEl = document.getElementById("micOut");
            if (!SR) {
                stEl.textContent = "Tarayıcı mikrofon API desteklemiyor.";
                return;
            }
            const rec = new SR();
            rec.lang = "tr-TR";
            rec.interimResults = false;
            stEl.textContent = "Dinleniyor...";
            rec.onresult = (e) => {
                const txt = e.results[0][0].transcript || "";
                outEl.value = txt;
                stEl.textContent = "Alındı (Kopyalayıp alttaki kutuya yapıştırabilirsin).";
            };
            rec.onerror = () => { stEl.textContent = "Mikrofon izni/hata oluştu."; };
            rec.onend = () => { if (stEl.textContent === "Dinleniyor...") stEl.textContent = "Tamamlandı."; };
            rec.start();
        }
        function copyMic() {
            const outEl = document.getElementById("micOut");
            if (!outEl.value) return;
            navigator.clipboard?.writeText(outEl.value);
            document.getElementById("micStatus").textContent = "Panoya kopyalandı.";
        }
    </script>
    """
    components.html(html, height=52)


def build_image_url(prompt_text):
    cleaned = prompt_text.lower()
    for kw in [
        "görsel üret", "resim çiz", "görsel çiz", "resim oluştur",
        "görsel oluştur", "çiz", "bana", "bir", "lütfen", "yap"
    ]:
        cleaned = cleaned.replace(kw, " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip() or prompt_text.strip()
    seed = random.randint(1, 999999)
    full_prompt = f"high detail, crisp lighting, clean composition, {cleaned}"
    encoded = urllib.parse.quote(full_prompt)
    return f"https://image.pollinations.ai/prompt/{encoded}?width=1024&height=1024&seed={seed}&nologo=true"


# --- YENİLİKLER PENCERESİ ---
@st.dialog("Yenilikler")
def show_whats_new_dialog():
    st.markdown(
        """
Yiğit AI Premium geri döndü! Artık daha fazla ayarlarla çalıştırabilirsiniz!
Yeni modeller: AI explorer 1 ve Yiğit Bling 1 çıktı. Yiğit AI'yı daha hızlı kullanın!

**YİĞİT AI YI KULLANDIĞINIZ İÇİN TEŞEKKÜR EDERİZ.**
        """
    )
    st.write("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Kapat", use_container_width=True, type="primary"):
            st.session_state.whats_new_dismissed = True
            st.rerun()
    with col2:
        if st.button("Bir daha gösterme", use_container_width=True):
            st.session_state.whats_new_dismissed = True
            st.session_state.ui_prefs["hide_whats_new"] = True
            save_prefs(st.session_state.ui_prefs)
            st.rerun()


# --- SESSION STATES ---
if "ui_prefs" not in st.session_state:
    st.session_state.ui_prefs = load_prefs()

if "whats_new_dismissed" not in st.session_state:
    st.session_state.whats_new_dismissed = False

if "sessions" not in st.session_state:
    loaded = load_store()
    if loaded:
        st.session_state.sessions = loaded
    else:
        first_id = str(uuid.uuid4())
        st.session_state.sessions = {first_id: {"title": "Yeni Sohbet", "messages": []}}
        save_store(st.session_state.sessions)

if (
    "current_session_id" not in st.session_state
    or st.session_state.current_session_id not in st.session_state.sessions
):
    st.session_state.current_session_id = list(st.session_state.sessions.keys())[0]

if "last_spoken_id" not in st.session_state:
    st.session_state.last_spoken_id = ""


def persist_sessions():
    save_store(st.session_state.sessions)


# İlk açılışta Yenilikler penceresini göster
if not st.session_state.ui_prefs.get("hide_whats_new", False) and not st.session_state.whats_new_dismissed:
    show_whats_new_dialog()


# --- SOL YAN MENÜ ---
with st.sidebar:
    st.title("💎 Yiğit AI Ayarlar")
    st.success("istediğiniz ayarları seçin.")
    if st.button("✨ Yenilikleri Göster", use_container_width=True):
        st.session_state.whats_new_dismissed = False
        st.session_state.ui_prefs["hide_whats_new"] = False
        save_prefs(st.session_state.ui_prefs)
        st.rerun()
    st.write("---")

    # 0. ÇOKLU SOHBET OTURUMLARI
    st.subheader("💬 Kayıtlı Sohbetler")
    if st.button("➕ Yeni Sohbet", use_container_width=True, type="primary"):
        new_id = str(uuid.uuid4())
        st.session_state.sessions[new_id] = {"title": "Yeni Sohbet", "messages": []}
        st.session_state.current_session_id = new_id
        persist_sessions()
        st.rerun()

    for s_id in list(st.session_state.sessions.keys()):
        s_title = st.session_state.sessions[s_id].get("title", "Sohbet")
        is_current = s_id == st.session_state.current_session_id
        col_a, col_b = st.columns([0.82, 0.18])
        with col_a:
            label = f"▶ {s_title[:22]}" if is_current else s_title[:24]
            if st.button(label, key=f"open_{s_id}", use_container_width=True):
                st.session_state.current_session_id = s_id
                st.rerun()
        with col_b:
            if len(st.session_state.sessions) > 1:
                if st.button("🗑️", key=f"del_{s_id}"):
                    del st.session_state.sessions[s_id]
                    if is_current:
                        st.session_state.current_session_id = list(st.session_state.sessions.keys())[0]
                    persist_sessions()
                    st.rerun()

    st.write("---")

    # 1. ÇALIŞMA MODU
    st.subheader("🎯 Çalışma Modu")
    ai_mode = st.selectbox(
        "Uzmanlık Alanı Seçin:",
        [
            "Genel Asistan",
            "💻 Teknoloji & Yazılım",
            "🎵 Müzik & Müzikal Uzman",
            "🎨 Görsel Üretme",
        ],
    )

    # 2. MODEL SEÇİMİ
    st.subheader("💎 Model Seçimi")
    selected_model_label = st.selectbox(
        "Çekirdek Seçin:",
        ["AI explorer 1", "Yiğit Bling 1"],
    )

    base_prompt = (
        "Senin adın Yiğit AI. Sana adın ne diye sorarlarsa 'Ben Yiğit AI' de. "
        "Seni kimin geliştirdiği sorulursa 'Ben Yiğit tarafından geliştirildim' de. "
        "Her zaman Türkçe, net ve yardımcı yanıtlar ver."
    )

    if ai_mode == "💻 Teknoloji & Yazılım":
        system_prompt = (
            base_prompt
            + " Şu an Teknoloji ve Yazılım Modundasın. Donanım, yazılım, kodlama, "
            "işletim sistemleri ve teknoloji konularında derinlemesine teknik bilgi ver."
        )
    elif ai_mode == "🎵 Müzik & Müzikal Uzman":
        system_prompt = (
            base_prompt
            + " Şu an Müzik Modundasın. Şarkı sözü yazımı, beste yapıları, "
            "müzik tarzları ve enstrümanlar konusunda uzman bir prodüktör gibi yanıt ver."
        )
    elif ai_mode == "🎨 Görsel Üretme":
        system_prompt = (
            base_prompt
            + " Şu an Görsel Üretme Modundasın. Kullanıcının istediği sahneyi kısaca tarif et "
            "ve üretilen görsel için açıklayıcı bir not sun."
        )
    else:
        system_prompt = (
            base_prompt
            + " Kullanıcıya her konuda yardımcı olan samimi ve anlaşılır bir asistansın."
        )

    st.write("---")

    # 3. YANIT & SES AYARLARI
    st.subheader("⚙️ Yanıt ve Ses Ayarları")
    temperature = st.slider(
        "Yaratıcılık / Esneklik:", min_value=0.1, max_value=1.0, value=0.7, step=0.1
    )
    auto_speak = st.checkbox("Yanıtları otomatik sesli oku", value=False)

    st.write("---")

    # 4. YEDEKLEME VE GERİ YÜKLEME
    st.subheader("📜 Sohbet Yedekleme")
    active_session = st.session_state.sessions[st.session_state.current_session_id]
    active_messages = active_session["messages"]

    uploaded_history = st.file_uploader(
        "📥 Eski Sohbeti Yükle (.json)", type=["json"], key="history_upload"
    )
    if uploaded_history is not None:
        try:
            loaded_data = json.load(uploaded_history)
            if isinstance(loaded_data, list):
                active_session["messages"] = loaded_data
                persist_sessions()
                st.success("Sohbet geçmişi yüklendi ve kaydedildi!")
                st.rerun()
            elif isinstance(loaded_data, dict):
                st.session_state.sessions = loaded_data
                st.session_state.current_session_id = list(loaded_data.keys())[0]
                persist_sessions()
                st.success("Tüm sohbetler geri yüklendi!")
                st.rerun()
            else:
                st.error("Geçersiz JSON formatı.")
        except Exception:
            st.error("Geçersiz dosya.")

    json_history = json.dumps(active_messages, ensure_ascii=False, indent=2)
    st.download_button(
        label="💾 Bu Sohbeti İndir (.json)",
        data=json_history,
        file_name="yigit_ai_sohbet_yedegi.json",
        mime="application/json",
        use_container_width=True,
    )

    all_json_history = json.dumps(st.session_state.sessions, ensure_ascii=False, indent=2)
    st.download_button(
        label="📦 Tüm Sohbetleri İndir (.json)",
        data=all_json_history,
        file_name="yigit_ai_tum_sohbetler.json",
        mime="application/json",
        use_container_width=True,
    )

    txt_lines = []
    for m in active_messages:
        role_name = "Kullanıcı" if m.get("role") == "user" else "Yiğit AI"
        txt_lines.append(f"{role_name}: {extract_text(m.get('content', ''))}\n")
    txt_history = "\n".join(txt_lines) if txt_lines else "Henüz mesaj yok."

    st.download_button(
        label="📄 Metin Olarak İndir (.txt)",
        data=txt_history,
        file_name="yigit_ai_sohbet_gecmisi.txt",
        mime="text/plain",
        use_container_width=True,
    )

    st.write("---")
    if st.button("🧹 Aktif Sohbeti Temizle", use_container_width=True):
        active_session["messages"] = []
        active_session["title"] = "Yeni Sohbet"
        persist_sessions()
        st.rerun()

# --- ANA EKRAN ---
active_session = st.session_state.sessions[st.session_state.current_session_id]
messages = active_session["messages"]

st.title("💎 Yiğit AI - Premium sürüm")
st.write(
    f"Oturum: **{active_session.get('title', 'Yeni Sohbet')}** | "
    f"Mod: **{ai_mode}** | Model: **{selected_model_label}** | Mesaj: **{len(messages)}**"
)

# --- DOSYA VE GÖRSEL YÜKLEME ---
file_info = ""
image_payload_data = None

with st.expander("📁 Dosya & Görsel Analiz Köşesi"):
    uploaded_file = st.file_uploader(
        "Görsel (.jpg, .png) veya herhangi bir dosya yükleyin", type=None
    )

    if uploaded_file is not None:
        file_name = uploaded_file.name
        file_extension = file_name.split(".")[-1].lower() if "." in file_name else ""

        try:
            file_bytes = uploaded_file.read()
            if file_extension in ["jpg", "jpeg", "png", "webp"]:
                encoded_image = base64.b64encode(file_bytes).decode("utf-8")
                mime_type = uploaded_file.type if uploaded_file.type else f"image/{file_extension}"
               image_payload_data = {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{encoded_image}"},
                }
