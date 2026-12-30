import base64
from datetime import datetime
import json
import os
import random
import re
import urllib.parse
import uuid
from zoneinfo import ZoneInfo
import requests
import streamlit as st
import streamlit.components.v1 as components

# --- SAYFA AYARLARI ---
st.set_page_config(
    page_title="Yiğit AI - Premium sürüm",
    page_icon="💎",
    layout="wide",
)

# --- API ANAHTARI (TAVILY YOK) ---
api_key = st.secrets.get("OPENROUTER_API_KEY", "") or os.getenv("OPENROUTER_API_KEY", "")

# --- GİZLİ MODEL EŞLEMESİ ---
MODEL_REGISTRY = {
    "AI explorer 1": [
        "openrouter/free",
        "qwen/qwen-2.5-72b-instruct:free",
        "qwen/qwen-2.5-7b-instruct:free",
    ],
    "Yiğit Bling 1": [
        "openrouter/free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "meta-llama/llama-3.2-11b-vision-instruct:free",
    ],
}

# Yalnızca gerçek dış bilgi gerektiren sorgularda tetiklenir
WEB_TRIGGER_RE = re.compile(
    r"\b(nedir|kimdir|ne zaman|nerede|hangi yıl|başkent|nüfus|tarihi|özeti|haber|sonuç|2025|2026)\b",
    re.IGNORECASE,
)

# Kimlik / kota / sistem sorularını webden koru
SKIP_WEB_RE = re.compile(
    r"\b(seni kim|adın ne|yiğit ai|kota|limit|yavaş|nasıl çalış|kod yaz|özetle|çevir)\b",
    re.IGNORECASE,
)

# --- TEK DOSYA DİL / ÇEVİRİ / GÜVENLİK BLOĞU (app.py) ---
BAD_REPLY_PATTERNS = [
    r"\bdenizietweeni\b",
    r"\bresmadırı\b",
    r"\byuvan\b",
    r"\bevresel sürecin uzunluğu\b",
    r"\bcevap tavanımda\b",
    r"bosphorus.*gölet",
    r"boğaz.*gölet",
    r"liquid ai tarafından geliştirildim",
    r"\boperating system\b",
    r"\bwindows['’]tı\b",
    r"\bdosyalinma\b",
    r"\bmicrosoft['’]in\b",
    r"\bsoyinizdeki\b",
    r"\btemsiirdir\b",
]
BAD_REPLY_RE = re.compile("|".join(BAD_REPLY_PATTERNS), re.IGNORECASE)

BAD_WEB_SNIPPET_RE = re.compile(
    r"\b(operating system|windows['’]tı|dosyalinma|microsoft['’]in|soyinizdeki|temsiirdir)\b",
    re.IGNORECASE,
)

SAFE_FALLBACK_REPLIES = {
    "istanbul": (
        "### İstanbul'un Konumu ve Önemi\n"
        "İstanbul, Türkiye'nin kuzeybatısında, Marmara Bölgesi'nde yer alır ve "
        "İstanbul Boğazı (Karadeniz ile Marmara Denizi'ni bağlayan su yolu) "
        "üzerinden Avrupa ile Asya kıtalarını birbirine bağlar.\n\n"
        "- **Coğrafi konum:** Kuzeybatı Türkiye, Marmara Bölgesi.\n"
        "- **Stratejik rol:** Deniz ticareti, kültür, tarih ve ekonomi merkezi."
    ),
    "windows": (
        "### Windows Nedir?\n"
        "Windows, Microsoft tarafından geliştirilen ve kişisel bilgisayarlar, "
        "iş istasyonları ve sunucularda yaygın kullanılan işletim sistemi ailesidir.\n\n"
        "- **Temel görev:** Donanım kaynaklarını yönetmek, uygulama çalıştırmak ve dosya sistemi sunmak.\n"
        "- **Örnek kullanım:** Günlük ofis işleri, yazılım geliştirme ve kurumsal sunucu yönetimi."
    ),
    "default": (
        "### Güvenli Yedek Yanıt\n"
        "Bu yanıtta dil veya kaynak tutarsızlığı algılandığı için güvenli yedek "
        "katmana geçildi.\n\n"
        "- **Ne yapabilirsin:** Soruyu daha net yaz veya hangi açıdan (tanım, örnek, adım) "
        "açıklanmasını istediğini belirt."
    ),
}

# --- OTOMATİK SOHBET VE TERCİH KAYIT DOSYALARI ---
SAVE_DIR = "saved_chats"
os.makedirs(SAVE_DIR, exist_ok=True)
STORE_FILE = os.path.join(SAVE_DIR, "yigit_ai_sessions.json")
PREFS_FILE = os.path.join(SAVE_DIR, "ui_prefs.json")
GUARD_LOG_FILE = os.path.join(SAVE_DIR, "guard_triggers.log")


def now_hhmm() -> str:
    try:
        return datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%H:%M")
    except Exception:
        return datetime.now().strftime("%H:%M")


def load_prefs():
    if not os.path.exists(PREFS_FILE):
        return {"hide_whats_new": False}
    try:
        with open(PREFS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return {"hide_whats_new": bool(data.get("hide_whats_new", False))}
    except Exception:
        pass
    return {"hide_whats_new": False}


def save_prefs(prefs):
    try:
        with open(PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(prefs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def log_guard_trigger(prompt_text: str, raw_reply: str):
    try:
        entry = {
            "time": now_hhmm(),
            "prompt": (prompt_text or "")[:300],
            "raw_reply": (raw_reply or "")[:500],
        }
        with open(GUARD_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def clean_web_snippet(snippet: str, max_len: int = 220) -> str:
    text = re.sub(r"<[^>]+>", " ", str(snippet or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if not text or BAD_WEB_SNIPPET_RE.search(text):
        return ""
    return text[:max_len]


def polish_tr_sentence(text: str) -> str:
    cleaned = str(text or "").strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(
        r"(%\d+)[’']?(?:ını|ini|unu|ünü)\b",
        r"\1'ini",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


def sanitize_reply(reply_text: str, user_prompt: str = "") -> tuple[str, bool]:
    text = polish_tr_sentence(reply_text)
    if not text:
        return SAFE_FALLBACK_REPLIES["default"], True

    if BAD_REPLY_RE.search(text):
        log_guard_trigger(user_prompt, text)
        q = (user_prompt or "").lower()
        if "istanbul" in q or "boğaz" in q:
            return SAFE_FALLBACK_REPLIES["istanbul"], True
        if "windows" in q:
            return SAFE_FALLBACK_REPLIES["windows"], True
        return SAFE_FALLBACK_REPLIES["default"], True

    return text, False


def sanitize_content_for_storage(content):
    if isinstance(content, list):
        cleaned = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                cleaned.append({"type": "text", "text": "[Görsel eki yüklendi]"})
            else:
                cleaned.append(part)
        return cleaned
    return content


def sanitize_sessions_for_storage(sessions):
    safe = {}
    for s_id, s_data in (sessions or {}).items():
        if not isinstance(s_data, dict):
            continue
        msgs = []
        for m in s_data.get("messages", []):
            if not isinstance(m, dict):
                continue
            msg_item = {
                "id": m.get("id", str(uuid.uuid4())),
                "role": m.get("role", "assistant"),
                "content": sanitize_content_for_storage(m.get("content", "")),
            }
            if m.get("edited"):
                msg_item["edited"] = True
            if m.get("edited_at"):
                msg_item["edited_at"] = str(m.get("edited_at"))[:8]
            msgs.append(msg_item)
        safe[s_id] = {
            "title": str(s_data.get("title", "Yeni Sohbet"))[:60],
            "messages": msgs[-120:],
        }
    return safe


def load_store():
    if not os.path.exists(STORE_FILE):
        return {}
    try:
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return sanitize_sessions_for_storage(data)
    except Exception:
        pass
    return {}


def save_store(store_data):
    try:
        safe_data = sanitize_sessions_for_storage(store_data)
        tmp_file = f"{STORE_FILE}.tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(safe_data, f, ensure_ascii=False, indent=2)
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


def replace_text_in_content(content, new_text: str):
    if isinstance(content, list):
        updated = []
        replaced = False
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text" and not replaced:
                updated.append({"type": "text", "text": new_text})
                replaced = True
            else:
                updated.append(part)
        if not replaced:
            updated.insert(0, {"type": "text", "text": new_text})
        return updated
    return new_text


@st.cache_data(show_spinner=False)
def build_export_payloads(serialized_sessions, active_session_id):
    sessions = json.loads(serialized_sessions)
    active_msgs = sessions.get(active_session_id, {}).get("messages", [])
    active_json = json.dumps(active_msgs, ensure_ascii=False, indent=2)
    all_json = json.dumps(sessions, ensure_ascii=False, indent=2)
    txt_lines = []
    for m in active_msgs:
        sender = "Kullanıcı" if m.get("role") == "user" else "Yiğit AI"
        suffix = ""
        if m.get("role") == "user" and m.get("edited"):
            edited_at = str(m.get("edited_at") or "").strip()
            suffix = f" [düzenlendi {edited_at}]".strip()
        txt_lines.append(f"{sender}{suffix}: {extract_text(m.get('content', ''))}\n")
    active_txt = "\n".join(txt_lines) if txt_lines else "Henüz mesaj yok."
    return active_json, all_json, active_txt


def build_api_messages(system_prompt, messages, limit=6):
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


def should_fetch_web(query: str) -> bool:
    q = (query or "").strip()
    if len(q) < 5 or SKIP_WEB_RE.search(q):
        return False
    return bool(WEB_TRIGGER_RE.search(q))


@st.cache_data(ttl=900, show_spinner=False)
def fetch_fast_web_context(query: str) -> str:
    q = " ".join((query or "").split())[:120]
    if not q:
        return ""
    lines = []

    try:
        r = requests.get(
            "https://tr.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": q,
                "srlimit": 2,
                "format": "json",
                "utf8": 1,
            },
            headers={"User-Agent": "YigitAI/1.0"},
            timeout=3,
        )
        if r.status_code == 200:
            hits = (r.json().get("query") or {}).get("search") or []
            for h in hits[:2]:
                title = h.get("title", "")
                snippet = clean_web_snippet(h.get("snippet", ""), 180)
                if title and snippet:
                    lines.append(f"- Wikipedia ({title}): {snippet}")
    except Exception:
        pass

    if not lines:
        try:
            r = requests.get(
                "https://api.duckduckgo.com/",
                params={"q": q, "format": "json", "no_html": 1, "skip_disambig": 1},
                headers={"User-Agent": "YigitAI/1.0"},
                timeout=3,
            )
            if r.status_code == 200:
                data = r.json()
                abstract = clean_web_snippet(data.get("AbstractText") or "", 220)
                heading = (data.get("Heading") or "").strip()
                if abstract:
                    lines.append(f"- DDG ({heading or q}): {abstract}")
        except Exception:
            pass

    return "\n".join(lines[:3])


def stream_openrouter_response(route_model, headers, api_messages, temperature, max_tokens=1600):
    payload = {
        "model": route_model,
        "messages": api_messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    with requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=headers,
        json=payload,
        stream=True,
        timeout=30,
    ) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        resp.encoding = "utf-8"
        for raw_line in resp.iter_lines(decode_unicode=False):
            if not raw_line:
                continue
            line_str = raw_line.decode("utf-8", errors="replace")
            if not line_str.startswith("data:"):
                continue
            data_str = line_str[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
                choices = chunk.get("choices") or []
                if choices:
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        yield delta
            except Exception:
                continue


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


if not st.session_state.ui_prefs.get("hide_whats_new", False) and not st.session_state.whats_new_dismissed:
    show_whats_new_dialog()


# --- SOL YAN MENÜ ---
with st.sidebar:
    st.title("💎 Yiğit AI Ayarlar")
    st.success("istediğiniz ayarı seçin.")
    if st.button("✨ Yenilikleri Göster", use_container_width=True):
        st.session_state.whats_new_dismissed = False
        st.session_state.ui_prefs["hide_whats_new"] = False
        save_prefs(st.session_state.ui_prefs)
        st.rerun()
    st.write("---")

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

    st.subheader("💎 Model Seçimi")
    col_model, col_menu = st.columns([0.82, 0.18], vertical_alignment="bottom")
    with col_model:
        selected_model_label = st.selectbox(
            "Çekirdek Seçin:",
            ["AI explorer 1", "Yiğit Bling 1"],
            label_visibility="collapsed",
        )
    with col_menu:
        with st.popover("⋮"):
            if selected_model_label == "AI explorer 1":
                st.markdown("**AI explorer 1 Özellikleri**")
                st.caption("• Detaylı genel sohbet ve açıklama")
                st.caption("• Kod, analiz ve yapılandırılmış yanıt")
                st.caption("• Çoklu sohbet ve yedekleme uyumlu")
            else:
                st.markdown("**Yiğit Bling 1 Özellikleri**")
                st.caption("• Akıcı Türkçe ve yaratıcı ifadeler")
                st.caption("• Müzik, metin ve özet modları")
                st.caption("• Sesli okuma ve görsel mod desteği")

    base_prompt = (
        "Senin adın Yiğit AI. Yalnızca doğrudan 'senin adın ne' diye sorulursa 'Ben Yiğit AI' de. "
        "Yalnızca doğrudan 'seni kim geliştirdi' veya 'seni kim yaptı' diye sorulursa "
        "'Ben Yiğit tarafından geliştirildim' de; başka bir şarkı, film, oyun veya eser için "
        "'kim yaptı' sorulduğunda ASLA kendinden bahsetme, o eserin sahibini anlat. "
        "Yanıtlarını her zaman akıcı, doğru ve kapsamlı Türkçe ile ver: önce 1-2 cümlelik "
        "doğrudan özet yaz, ardından kısa ara başlıklar (###) ve maddelerle detaylandır, "
        "uygunsa somut örnek veya uygulama adımı ekle. WEB ÖZETİ verildiyse yalnızca kopyalama "
        "yapma; kendi cümlelerinle açıkla ve eksik konum/tanım bilgilerini tamamla."
    )

    if ai_mode == "💻 Teknoloji & Yazılım":
        system_prompt = (
            base_prompt
            + " Şu an Teknoloji ve Yazılım Modundasın. Mimari kararları, adımları, "
            "kod örneklerini ve olası hataları net başlıklarla anlat."
        )
    elif ai_mode == "🎵 Müzik & Müzikal Uzman":
        system_prompt = (
            base_prompt
            + " Şu an Müzik Modundasın. Yapı, armoni, söz yaklaşımı ve prodüksiyon "
            "notlarını örneklerle detaylandır."
        )
    elif ai_mode == "🎨 Görsel Üretme":
        system_prompt = (
            base_prompt
            + " Şu an Görsel Üretme Modundasın. Sahneyi, ışıklandırmayı ve kompozisyonu "
            "açıkça tarif et."
        )
    else:
        system_prompt = (
            base_prompt
            + " Kullanıcıya her konuda kapsamlı, anlaşılır ve düzenli yanıtlar veren bir asistansın."
        )

    st.write("---")

    st.subheader("⚙️ Yanıt ve Ses Ayarları")
    temperature = st.slider("Yaratıcılık / Esneklik:", min_value=0.1, max_value=1.0, value=0.7, step=0.1)
    auto_speak = st.checkbox("Yanıtları otomatik sesli oku", value=False)
    web_enabled = st.checkbox("Hızlı web özeti (Wikipedia/DDG)", value=True)

    st.write("---")

    st.subheader("📜 Sohbet Yedekleme")
    active_session = st.session_state.sessions[st.session_state.current_session_id]

    uploaded_history = st.file_uploader("📥 Eski Sohbeti Yükle (.json)", type=["json"], key="history_upload")
    if uploaded_history is not None:
        try:
            loaded_data = json.load(uploaded_history)
            if isinstance(loaded_data, list):
                active_session["messages"] = sanitize_sessions_for_storage(
                    {"tmp": {"title": active_session.get("title", "Sohbet"), "messages": loaded_data}}
                )["tmp"]["messages"]
                persist_sessions()
                st.success("Sohbet geçmişi yüklendi ve kaydedildi!")
                st.rerun()
            elif isinstance(loaded_data, dict):
                cleaned = sanitize_sessions_for_storage(loaded_data)
                if cleaned:
                    st.session_state.sessions = cleaned
                    st.session_state.current_session_id = list(cleaned.keys())[0]
                    persist_sessions()
                    st.success("Tüm sohbetler geri yüklendi!")
                    st.rerun()
                else:
                    st.error("Geçersiz JSON formatı.")
            else:
                st.error("Geçersiz JSON formatı.")
        except Exception:
            st.error("Geçersiz dosya.")

    serialized_store = json.dumps(sanitize_sessions_for_storage(st.session_state.sessions), ensure_ascii=False)
    json_history, all_json_history, txt_history = build_export_payloads(serialized_store, st.session_state.current_session_id)

    st.download_button("💾 Bu Sohbeti İndir (.json)", json_history, "yigit_ai_sohbet_yedegi.json", "application/json", use_container_width=True)
    st.download_button("📦 Tüm Sohbetleri İndir (.json)", all_json_history, "yigit_ai_tum_sohbetler.json", "application/json", use_container_width=True)
    st.download_button("📄 Metin Olarak İndir (.txt)", txt_history, "yigit_ai_sohbet_gecmisi.txt", "text/plain", use_container_width=True)

    st.write("---")
    if st.button("🧹 Aktif Sohbeti Temizle", use_container_width=True):
        active_session["messages"] = []
        active_session["title"] = "Yeni Sohbet"
        persist_sessions()
        st.rerun()

# --- ANA EKRAN ---
active_session = st.session_state.sessions[st.session_state.current_session_id]
messages = active_session["messages"]

st.title("💎 Yiğit AI PREMİUM")
st.write(
    f"Oturum: **{active_session.get('title', 'Yeni Sohbet')}** | "
    f"Mod: **{ai_mode}** | Model: **{selected_model_label}** | Mesaj: **{len(messages)}**"
)

file_info = ""
image_payload_data = None

with st.expander("📁 Dosya & Görsel Analiz Köşesi"):
    uploaded_file = st.file_uploader("Görsel (.jpg, .png) veya herhangi bir dosya yükleyin", type=None)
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
                st.image(file_bytes, caption=f"Yüklenen Görsel: {file_name}", width=300)
                st.success(f"🖼️ **'{file_name}'** yüklendi!")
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
for idx, message in enumerate(messages):
    role = message.get("role", "assistant")
    with st.chat_message(role):
        content = message.get("content", "")
        if role == "user" and message.get("edited"):
            edited_at = str(message.get("edited_at") or "").strip()
            badge_text = f"düzenlendi · {edited_at}" if edited_at else "düzenlendi"
            st.markdown(
                f'<span style="display:inline-block;background:#262b36;color:#cbd5e1;'
                f'border:1px solid #475569;border-radius:999px;padding:1px 8px;'
                f'font-size:11px;margin-bottom:4px;">{badge_text}</span>',
                unsafe_allow_html=True,
            )

        if isinstance(content, dict):
            if content.get("generated_image"):
                try:
                    st.image(content["generated_image"], caption="Yiğit AI Tarafından Üretildi", width=540)
                except Exception:
                    st.warning("Görsel şu an görüntülenemedi.")
            st.markdown(content.get("text", ""))
        elif isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    st.markdown(part.get("text", ""))
                elif part.get("type") == "image_url":
                    st.image(part["image_url"]["url"], width=300)
        else:
            st.markdown(content)

        if role == "user":
            msg_id = message.get("id", f"{st.session_state.current_session_id}_{idx}")
            with st.popover("✏️ Düzenle"):
                current_txt = extract_text(content)
                edited_txt = st.text_area(
                    "Mesajı düzelt:",
                    value=current_txt,
                    key=f"edit_area_{msg_id}",
                    height=90,
                )
                c_save, c_regen = st.columns(2)
                with c_save:
                    if st.button("Kaydet", key=f"save_edit_{msg_id}", use_container_width=True):
                        clean_edited = (edited_txt or "").strip()
                        if clean_edited:
                            message["content"] = replace_text_in_content(content, clean_edited)
                            message["edited"] = True
                            message["edited_at"] = now_hhmm()
                            persist_sessions()
                            st.rerun()
                with c_regen:
                    if st.button("Kaydet & Yeniden Sor", key=f"regen_edit_{msg_id}", type="primary", use_container_width=True):
                        clean_edited = (edited_txt or "").strip()
                        if clean_edited:
                            message["content"] = replace_text_in_content(content, clean_edited)
                            message["edited"] = True
                            message["edited_at"] = now_hhmm()
                            del messages[idx + 1 :]
                            st.session_state["pending_regen_prompt"] = clean_edited
                            st.session_state["pending_regen_idx"] = idx
                            persist_sessions()
                            st.rerun()

        if role == "assistant":
            msg_id = message.get("id", f"{st.session_state.current_session_id}_{idx}")
            should_auto = bool(auto_speak and st.session_state.last_spoken_id == msg_id)
            render_voice_controls(extract_text(content), f"msg_{idx}", auto_play=should_auto)
            if should_auto:
                st.session_state.last_spoken_id = ""

render_mic_input()

prompt = st.chat_input("Yiğit AI'ya bir şey sorun...")
pending_regen_prompt = st.session_state.pop("pending_regen_prompt", None)
pending_regen_idx = st.session_state.pop("pending_regen_idx", None)

active_prompt = prompt or pending_regen_prompt
is_regen = bool(pending_regen_prompt and not prompt)

if active_prompt:
    if not api_key:
        st.error("API anahtarı bulunamadı! Streamlit Secrets bölümüne `OPENROUTER_API_KEY` ekleyin.")
    else:
        if len(messages) == 0:
            active_session["title"] = active_prompt.strip()[:28] or "Yeni Sohbet"

        image_keywords = ["görsel üret", "resim çiz", "görsel çiz", "resim oluştur", "görsel oluştur"]
        is_image_mode = ai_mode == "🎨 Görsel Üretme" or any(k in active_prompt.lower() for k in image_keywords)

        has_image = False
        if not is_regen:
            has_image = image_payload_data is not None
            if has_image:
                user_content_structure = [
                    {"type": "text", "text": f"{file_info}\n\n{active_prompt}".strip() if file_info else active_prompt},
                    image_payload_data,
                ]
            else:
                user_content_structure = (
                    f"{file_info}\n\n--- KULLANICI SORUSU ---\n{active_prompt}" if file_info else active_prompt
                )

            messages.append(
                {
                    "id": str(uuid.uuid4()),
                    "role": "user",
                    "content": user_content_structure,
                }
            )
            persist_sessions()

            with st.chat_message("user"):
                st.markdown(active_prompt)
                if has_image:
                    st.image(image_payload_data["image_url"]["url"], width=300)
        else:
            if isinstance(pending_regen_idx, int) and 0 <= pending_regen_idx < len(messages):
                regen_content = messages[pending_regen_idx].get("content", "")
                if isinstance(regen_content, list):
                    has_image = any(
                        isinstance(p, dict) and p.get("type") == "image_url" for p in regen_content
                    )

        with st.chat_message("assistant"):
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Title": "Yigit AI Streamlit",
            }
            api_messages = build_api_messages(system_prompt, messages, limit=6)

            if web_enabled and not is_image_mode and not has_image and should_fetch_web(active_prompt):
                web_ctx = fetch_fast_web_context(active_prompt)
                if web_ctx and api_messages:
                    last_user_msg = api_messages[-1]
                    if isinstance(last_user_msg.get("content"), str):
                        last_user_msg["content"] = (
                            f"WEB ÖZETİ:\n{web_ctx}\n\nSORU: {last_user_msg['content']}"
                        )

            candidate_models = MODEL_REGISTRY.get(selected_model_label, MODEL_REGISTRY["AI explorer 1"])
            success = False
            response_text = ""
            errors = []

            if is_image_mode:
                img_url = build_image_url(active_prompt)
                try:
                    st.image(img_url, caption="Yiğit AI Tarafından Üretildi", width=540)
                except Exception:
                    st.warning("Görsel şu an görüntülenemedi.")
                caption_text = f"'{active_prompt}' isteği için görsel hazırlandı."
                new_msg_id = str(uuid.uuid4())
                messages.append(
                    {
                        "id": new_msg_id,
                        "role": "assistant",
                        "content": {"text": caption_text, "generated_image": img_url},
                    }
                )
                persist_sessions()
                if auto_speak:
                    st.session_state.last_spoken_id = new_msg_id
                st.rerun()
            else:
                for route_model in candidate_models:
                    try:
                        streamed = st.write_stream(
                            stream_openrouter_response(
                                route_model,
                                headers,
                                api_messages,
                                temperature,
                                max_tokens=1600,
                            )
                        )
                        response_text = str(streamed or "").strip()
                        if response_text:
                            success = True
                            break
                    except Exception as e:
                        errors.append(f"{route_model} -> {e}")

                if success and response_text:
                    clean_reply, used_guard = sanitize_reply(response_text, active_prompt)
                    if used_guard:
                        st.warning("Bozuk çeviri/halüsinasyon filtresi tetiklendi; güvenli yedek yanıt gösterildi.")
                        st.markdown(clean_reply)

                    new_msg_id = str(uuid.uuid4())
                    messages.append({"id": new_msg_id, "role": "assistant", "content": clean_reply})
                    persist_sessions()
                    if auto_speak:
                        st.session_state.last_spoken_id = new_msg_id
                    render_voice_controls(clean_reply, f"msg_{len(messages)-1}", auto_play=bool(auto_speak))
                else:
                    st.error(f"{selected_model_label} şu an yoğun veya yanıt veremedi. Lütfen tekrar dene.")
                    if errors:
                        with st.expander("Teknik Detay"):
                            st.code("\n".join(errors))
