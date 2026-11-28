import json
import random
import re
import urllib.parse
import uuid
import base64
import requests
import streamlit as st
import streamlit.components.v1 as components

# --- SAYFA AYARLARI ---
st.set_page_config(
    page_title="YİĞİT AI",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- BULUT SUNUCU ADRESİ ---
# Yerel test için: "http://127.0.0.1:8000/chat"
# Canlı sunucu için: "https://senin-sunucun.onrender.com/chat"
CLOUD_SERVER_URL = "https://SENIN-SUNUCU-ADRESIN.onrender.com/chat"

# --- ÇOKLU SOHBET (CHAT SESSIONS) YÖNETİMİ ---
if "sessions" not in st.session_state:
    st.session_state.sessions = {}

if "current_session_id" not in st.session_state or st.session_state.current_session_id not in st.session_state.sessions:
    default_id = str(uuid.uuid4())
    st.session_state.sessions[default_id] = {"title": "Yeni Sohbet", "messages": []}
    st.session_state.current_session_id = default_id


def ask_yigitai_brain(api_messages, preferred_family="qwen"):
    """Kendi bulut sunucuna (YİĞİT AI Server) bağlanıp yanıt alır."""
    try:
        res = requests.post(
            CLOUD_SERVER_URL,
            json={"messages": api_messages, "preferred_family": preferred_family},
            timeout=30,
        )
        if res.status_code == 200:
            data = res.json()
            reply = (data.get("reply") or "").strip()
            if reply:
                return reply
    except Exception:
        pass

    return "Şu an yanıt hattı meşgul; aynı soruyu bir kez daha gönderirsen hemen devam edebiliriz."


# --- SOL YAN MENÜ (SIDEBAR) ---
with st.sidebar:
    st.markdown(
        """
        <div style="text-align: center; padding: 10px 0 6px 0;">
            <div style="font-size: 28px; font-weight: 800; letter-spacing: 1px;">
                💎 YİĞİT AI
            </div>
            <div style="font-size: 12px; color: #9aa0a6; margin-top: 4px; font-weight: 500;">
                Tamamen ücretsiz %100 güvenli hep güncellenir
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("---")

    if st.button("➕ Yeni Sohbet Başlat", use_container_width=True, type="primary"):
        new_id = str(uuid.uuid4())
        st.session_state.sessions[new_id] = {"title": "Yeni Sohbet", "messages": []}
        st.session_state.current_session_id = new_id
        st.rerun()

    st.markdown("### 📜 Sohbet Geçmişi")
    for s_id in list(st.session_state.sessions.keys()):
        s_title = st.session_state.sessions[s_id]["title"]
        is_current = (s_id == st.session_state.current_session_id)

        col_btn, col_del = st.columns([0.82, 0.18])
        with col_btn:
            short_title = f"{s_title[:16]}..." if len(s_title) > 16 else s_title
            btn_label = f"▶ 💬 {short_title}" if is_current else f"💬 {short_title}"
            if st.button(btn_label, key=f"select_{s_id}", use_container_width=True):
                st.session_state.current_session_id = s_id
                st.rerun()

        with col_del:
            if len(st.session_state.sessions) > 1:
                if st.button("🗑️", key=f"del_{s_id}"):
                    del st.session_state.sessions[s_id]
                    if is_current:
                        st.session_state.current_session_id = list(st.session_state.sessions.keys())[0]
                    st.rerun()

    st.write("---")

    st.subheader("⚙️ YİĞİT AI Seçenekler")
    ai_mode = st.selectbox(
        "Seçenekler",
        [
            "Genel Sohbet",
            "🎨 Görsel Tasarım & Çizim",
            "💻 Yazılım & Kodlama",
            "🧠 Derin Analiz",
            "🌍 Çeviri & Dil"
        ],
        label_visibility="collapsed"
    )

    preferred_family = st.selectbox(
        "Model Tercihi",
        ["qwen", "llama"],
        format_func=lambda x: "Qwen Öncelikli" if x == "qwen" else "Llama Öncelikli"
    )

    base_prompt = (
        "Senin adın YİĞİT AI. Sen YİĞİT tarafından geliştirilmiş en hızlı, en akıllı ve en açıklayıcı özel bir yapay zekasın. "
        "Asla 'ChatGPT', 'Gemini' veya 'OpenAI' gibi ifadeler kullanma. "
        "Seni kimin geliştirdiği sorulduğunda SADECE 'Ben Yiğit tarafından geliştirildim' de. "
        "Kullanıcıya her zaman en net, en hızlı, en tatmin edici ve en detaylı/açıklayıcı Türkçe yanıtları ver."
    )

    mode_additions = {
        "🎨 Görsel Tasarım & Çizim": " Şu an Görsel Tasarım Modundasın.",
        "💻 Yazılım & Kodlama": " Şu an Yazılım Modundasın. En hızlı ve hatasız kod mimarisini sun.",
        "🧠 Derin Analiz": " Şu an Analiz Modundasın. Konuları en ince detayına kadar açıkla.",
        "🌍 Çeviri & Dil": " Şu an Dil Modundasın.",
        "Genel Sohbet": " Kullanıcıya en yüksek kalitede, en hızlı ve açıklayıcı destek sağla."
    }
    system_prompt = base_prompt + mode_additions.get(ai_mode, "")

    st.write("---")
    st.subheader("📁 Dosya Yükleme")
    uploaded_file = st.file_uploader("Dosya Yükle", type=None, label_visibility="collapsed")

    file_info = ""
    image_payload_data = None

    if uploaded_file is not None:
        file_name = uploaded_file.name
        file_extension = file_name.split('.')[-1].lower()
        try:
            file_bytes = uploaded_file.read()
            if file_extension in ["jpg", "jpeg", "png", "webp"]:
                encoded_image = base64.b64encode(file_bytes).decode('utf-8')
                mime_type = uploaded_file.type if uploaded_file.type else f"image/{file_extension}"
                image_payload_data = {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{encoded_image}"}
                }
                st.success(f"🖼️ **'{file_name}'** yüklendi!")
            else:
                decoded_text = file_bytes.decode("utf-8", errors="replace")
                file_info = f"--- DOSYA İÇERİĞİ ({file_name}) ---\n{decoded_text}"
                st.success(f"📎 **'{file_name}'** yüklendi!")
        except Exception as e:
            st.error(f"Hata: {str(e)}")

# --- AKTİF SOHBETİ ÇEK ---
current_messages = st.session_state.sessions[st.session_state.current_session_id]["messages"]

# --- ANA EKRAN ---
st.markdown(
    """
    <div style="text-align: center; padding: 8px 0 12px 0;">
        <h1 style="margin: 0; font-size: 42px; font-weight: 900; letter-spacing: 1.5px;">
            💎 YİĞİT AI
        </h1>
        <p style="margin: 6px 0 0 0; font-size: 15px; color: #9aa0a6; font-weight: 500;">
            Tamamen ücretsiz %100 güvenli hep güncellenir
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("---")

# --- GEÇMİŞ MESAJLARI GÖSTER ---
for idx, message in enumerate(current_messages):
    with st.chat_message(message["role"]):
        content = message["content"]
        if isinstance(content, dict) and "generated_image" in content:
            try:
                st.image(content["generated_image"], caption="YİĞİT AI Tarafından Üretildi", width=600)
            except Exception:
                st.warning("Görsel şu an yüklenemedi.")
            st.markdown(content.get("text", ""))
        elif isinstance(content, str):
            st.markdown(content)
        elif isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    st.markdown(part["text"])
                elif part.get("type") == "image_url":
                    st.image(part["image_url"]["url"], width=350)

        if message["role"] == "assistant":
            text_to_read = (
                content.get("text", "Yanıt.") if isinstance(content, dict)
                else (content if isinstance(content, str) else "Yanıt.")
            )
            clean_text = re.sub(r'[\*#_`~-]', '', text_to_read)
            clean_text = re.sub(r'\s+', ' ', clean_text).strip()
            js_safe_text = json.dumps(clean_text, ensure_ascii=False)

            voice_html = f"""
            <div style="margin-top: 5px;">
                <button onclick="speakText_{idx}()" style="background-color: #2b2b2b; color: white; border: none; padding: 5px 10px; border-radius: 6px; cursor: pointer; font-size: 12px;">🔊 Sesli Dinle</button>
                <button onclick="stopSpeech()" style="background-color: #444; color: white; border: none; padding: 5px 10px; border-radius: 6px; cursor: pointer; font-size: 12px; margin-left: 5px;">⏹️ Durdur</button>
            </div>
            <script>
                function speakText_{idx}() {{
                    window.speechSynthesis.cancel();
                    var utterance = new SpeechSynthesisUtterance({js_safe_text});
                    utterance.lang = 'tr-TR';
                    window.speechSynthesis.speak(utterance);
                }}
                function stopSpeech() {{
                    window.speechSynthesis.cancel();
                }}
            </script>
            """
            components.html(voice_html, height=45)

# --- KULLANICI GİRDİSİ ---
prompt = st.chat_input("YİĞİT AI'ya bir soru sorun...")

if prompt:
    if len(current_messages) == 0:
        st.session_state.sessions[st.session_state.current_session_id]["title"] = prompt[:22]

    image_triggers = ["resmini çiz", "görselini çiz", "resim çiz", "görsel çiz", "resmini yap", "çiz", "draw "]
    is_image_request = any(trig in prompt.lower() for trig in image_triggers) or (ai_mode == "🎨 Görsel Tasarım & Çizim" and len(prompt.strip()) > 3)

    if image_payload_data:
        user_content = [{"type": "text", "text": prompt}, image_payload_data]
        current_messages.append({"role": "user", "content": user_content})
        image_payload_data = None
    else:
        full_prompt = f"{file_info}\n\n{prompt}" if file_info else prompt
        file_info = ""
        current_messages.append({"role": "user", "content": full_prompt})

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("YİĞİT AI düşünüyor..."):
            api_messages = [{"role": "system", "content": system_prompt}]
            for m in current_messages:
                m_content = m["content"]
                if isinstance(m_content, dict) and "text" in m_content:
                    api_messages.append({"role": m["role"], "content": m_content["text"]})
                elif isinstance(m_content, str):
                    api_messages.append({"role": m["role"], "content": m_content})
                elif isinstance(m_content, list):
                    text_part = "".join([p.get("text", "") for p in m_content if p.get("type") == "text"])
                    api_messages.append({"role": m["role"], "content": text_part})

            response_text = ask_yigitai_brain(api_messages, preferred_family=preferred_family)

        if is_image_request:
            clean_prompt = prompt.lower()
            for kw in ["resmini çiz", "görselini çiz", "resim çiz", "görsel çiz", "resmini yap", "bana", "bir", "lütfen", "çiz"]:
                clean_prompt = clean_prompt.replace(kw, "")
            seed = random.randint(1, 999999)
            enhanced_img_prompt = f"masterpiece, 8k resolution, highly detailed, photorealistic, cinematic lighting, {clean_prompt.strip() or prompt}"
            encoded_img_prompt = urllib.parse.quote(enhanced_img_prompt)
            generated_image_url = f"https://image.pollinations.ai/prompt/{encoded_img_prompt}?width=1280&height=720&model=flux&seed={seed}&nologo=true"

            try:
                st.image(generated_image_url, caption="YİĞİT AI Tarafından Üretildi", width=600)
            except Exception:
                st.warning("Görsel üretilirken geçici bir gecikme oluştu.")
            st.markdown(response_text)

            current_messages.append({
                "role": "assistant",
                "content": {
                    "text": response_text,
                    "generated_image": generated_image_url
                }
            })
        else:
            st.markdown(response_text)
            current_messages.append({"role": "assistant", "content": response_text})

        st.rerun()
