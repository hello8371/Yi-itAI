import json
import os
import uuid
import requests
import streamlit as st

# --- SAYFA AYARLARI ---
st.set_page_config(
    page_title="Yiğit AI - Gelişmiş Bulut Portalı",
    page_icon="💎",
    layout="wide",
)

# --- OPENROUTER API KEY ---
api_key = st.secrets.get("OPENROUTER_API_KEY", "")

# --- OTOMATİK SOHBET KAYIT DOSYASI ---
SAVE_DIR = "saved_chats"
os.makedirs(SAVE_DIR, exist_ok=True)
STORE_FILE = os.path.join(SAVE_DIR, "yigit_ai_sessions.json")


def load_store():
    """Diskteki kayıtlı sohbet oturumlarını yükler."""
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
    """Tüm sohbet oturumlarını diske JSON olarak kaydeder."""
    try:
        tmp_file = f"{STORE_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(store_data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, STORE_FILE)
    except Exception as e:
        st.warning(f"Otomatik kayıt sırasında uyarı: {e}")


def extract_text(content):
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
        content = m.get("content", "")
        if role in ("user", "assistant"):
            api_msgs.append({"role": role, "content": content})
    return api_msgs


# --- SESSION STATES ---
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


def persist_sessions():
    save_store(st.session_state.sessions)


# --- SOL YAN MENÜ ---
with st.sidebar:
    st.title("💎 Yiğit AI Ayarlar")
    st.success("Sohbetler otomatik kaydediliyor.")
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

    # 1. MOD SEÇİMİ
    st.subheader("🎯 Çalışma Modu")
    ai_mode = st.selectbox(
        "Uzmanlık Alanı Seçin:",
        ["Genel Asistan", "💻 Teknoloji & Yazılım", "🎵 Müzik & Müzikal Uzman"],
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
    else:
        system_prompt = (
            base_prompt
            + " Kullanıcıya her konuda yardımcı olan samimi ve anlaşılır bir asistansın."
        )

    st.write("---")

    # 2. SOHBET AYARLARI
    st.subheader("⚙️ Yanıt Ayarları")
    temperature = st.slider(
        "Yaratıcılık / Esneklik:", min_value=0.1, max_value=1.0, value=0.7, step=0.1
    )

    st.write("---")

    # 3. YEDEKLEME VE GERİ YÜKLEME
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
                # Tek sohbet mesaj listesi formatı
                active_session["messages"] = loaded_data
                persist_sessions()
                st.success("Sohbet geçmişi yüklendi ve kaydedildi!")
                st.rerun()
            elif isinstance(loaded_data, dict):
                # Tüm oturumlar formatı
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

st.title("💎 Yiğit AI - Multi-Fonksiyonel Bulut Portalı")
st.write(
    f"Oturum: **{active_session.get('title', 'Yeni Sohbet')}** | "
    f"Aktif Mod: **{ai_mode}** | Toplam Mesaj: **{len(messages)}**"
)

# --- 4. DOSYA VE GÖRSEL YÜKLEME ---
file_info = ""
image_payload_data = None

with st.expander("📁 Dosya & Görsel Analiz Köşesi (Görseller Desteklenir)"):
    uploaded_file = st.file_uploader(
        "Görsel (.jpg, .png) veya herhangi bir dosya yükleyin", type=None
    )

    if uploaded_file is not None:
        file_name = uploaded_file.name
        file_extension = file_name.split(".")[-1].lower() if "." in file_name else ""

        try:
            file_bytes = uploaded_file.read()
            if file_extension in ["jpg", "jpeg", "png", "webp"]:
                import base64

                encoded_image = base64.b64encode(file_bytes).decode("utf-8")
                mime_type = uploaded_file.type if uploaded_file.type else f"image/{file_extension}"
                image_payload_data = {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{encoded_image}"},
                }
                st.image(file_bytes, caption=f"Yüklenen Görsel: {file_name}", width=300)
                st.success(f"🖼️ **'{file_name}'** görseli başarıyla yüklendi!")
            else:
                try:
                    decoded_text = file_bytes.decode("utf-8")[:6000]
                    file_info = f"--- DOSYA ADI: {file_name} ---\n{decoded_text}"
                except UnicodeDecodeError:
                    file_info = f"--- DOSYA ADI: {file_name} (İkili Belge) ---"
                st.success(f"📎 **'{file_name}'** yüklendi!")
        except Exception as e:
            st.error(f"Hata: {str(e)}")

# --- MESAJLARI EKRANA YAZDIRMA ---
for message in messages:
    with st.chat_message(message.get("role", "assistant")):
        content = message.get("content", "")
        if isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    st.markdown(part.get("text", ""))
                elif part.get("type") == "image_url":
                    st.image(part["image_url"]["url"], width=300)
        else:
            st.markdown(content)

# --- KULLANICI GİRDİSİ VE API İSTEĞİ ---
prompt = st.chat_input("Yiğit AI'ya bir şey sorun...")

if prompt:
    if not api_key:
        st.error(
            "OpenRouter API anahtarı bulunamadı! Streamlit Secrets bölümüne `OPENROUTER_API_KEY` ekleyin."
        )
    else:
        if len(messages) == 0:
            active_session["title"] = prompt.strip()[:28] or "Yeni Sohbet"

        has_image = image_payload_data is not None

        if has_image:
            user_content_structure = [
                {
                    "type": "text",
                    "text": f"{file_info}\n\n{prompt}".strip() if file_info else prompt,
                },
                image_payload_data,
            ]
        else:
            user_content_structure = (
                f"{file_info}\n\n--- KULLANICI SORUSU ---\n{prompt}" if file_info else prompt
            )

        messages.append({"role": "user", "content": user_content_structure})
        persist_sessions()

        with st.chat_message("user"):
            st.markdown(prompt)
            if has_image:
                st.image(image_payload_data["image_url"]["url"], width=300)

        with st.chat_message("assistant"):
            with st.spinner("Yiğit AI yanıt hazırlıyor..."):
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "X-Title": "Yigit AI Streamlit",
                }

                api_messages = build_api_messages(system_prompt, messages, limit=12)

                candidate_models = [
                    "openrouter/free",
                    "meta-llama/llama-3.3-70b-instruct:free",
                    "qwen/qwen-2.5-7b-instruct:free",
                ]

                success = False
                response_text = ""
                errors = []

                for model_name in candidate_models:
                    payload = {
                        "model": model_name,
                        "messages": api_messages,
                        "temperature": temperature,
                    }
                    try:
                        response = requests.post(
                            "https://openrouter.ai/api/v1/chat/completions",
                            headers=headers,
                            json=payload,
                            timeout=40,
                        )
                        if response.status_code == 200:
                            result = response.json()
                            choices = result.get("choices") or []
                            if choices:
                                response_text = (
                                    (choices[0].get("message") or {}).get("content", "").strip()
                                )
                                if response_text:
                                    success = True
                                    break
                        else:
                            errors.append(
                                f"{model_name} -> HTTP {response.status_code}: {response.text[:180]}"
                            )
                    except Exception as e:
                        errors.append(f"{model_name} -> {e}")

                if success and response_text:
                    st.markdown(response_text)
                    messages.append({"role": "assistant", "content": response_text})
                    persist_sessions()
                else:
                    st.error(
                        "Şu an tüm ücretsiz modeller yoğun veya yanıt veremedi. Birkaç saniye sonra tekrar dene."
                    )
                    if errors:
                        with st.expander("Teknik Hata Detayı"):
                            st.code("\n".join(errors))
