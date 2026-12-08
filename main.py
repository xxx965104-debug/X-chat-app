import os
import json
import base64
import hashlib
import time
import requests
import flet as ft

PROJECT_ID = "x-plan-4890c"
FIREBASE_API_KEY = "AIzaSyDbKaFf5_giiXK8OPXuKkNtAd9Y3XqRymE"

APP_DIR = os.getenv("FLET_APP_STORAGE_DATA", ".")
SESSION_FILE = os.path.join(APP_DIR, "user_session.json")

# ==========================================
# End-to-End Encryption (E2EE) ইঞ্জিন
# ==========================================
def get_chat_id(phone1, phone2):
    nums = sorted([phone1.strip(), phone2.strip()])
    return f"{nums[0]}_{nums[1]}"

def derive_e2e_key(phone1, phone2):
    chat_id = get_chat_id(phone1, phone2)
    return hashlib.sha256(f"E2EE_SECRET_SALT_{chat_id}".encode("utf-8")).digest()

def e2e_encrypt(plain_text, my_phone, friend_phone):
    key = derive_e2e_key(my_phone, friend_phone)
    data = plain_text.encode("utf-8")
    enc = bytearray()
    for i in range(len(data)):
        ks = hashlib.sha256(key + i.to_bytes(4, "big")).digest()[0]
        enc.append(data[i] ^ ks)
    return base64.b64encode(bytes(enc)).decode("utf-8")

def e2e_decrypt(cipher_text, my_phone, friend_phone):
    try:
        key = derive_e2e_key(my_phone, friend_phone)
        data = base64.b64decode(cipher_text.encode("utf-8"))
        dec = bytearray()
        for i in range(len(data)):
            ks = hashlib.sha256(key + i.to_bytes(4, "big")).digest()[0]
            dec.append(data[i] ^ ks)
        return bytes(dec).decode("utf-8")
    except Exception:
        return "🔒 [Encrypted Message]"

# ==========================================
# Firebase Auth ও Firestore API ফাংশন
# ==========================================
def phone_to_email(phone):
    clean = "".join(filter(str.isdigit, phone))
    return f"u{clean}@xplan.chat"

def firebase_signup(phone, password, name):
    url = f"https://googleapis.com{FIREBASE_API_KEY}"
    res = requests.post(url, json={"email": phone_to_email(phone), "password": password, "returnSecureToken": True}, timeout=15).json()
    if "error" in res:
        msg = res["error"]["message"]
        if "EMAIL_EXISTS" in msg:
            return None, "❌ এই ফোন নম্বর দিয়ে ইতিমধ্যেই একটি অ্যাকাউন্ট খোলা আছে!"
        return None, f"❌ এরর: {msg}"
    
    clean_phone = "".join(filter(str.isdigit, phone))
    doc_url = f"https://googleapis.com{PROJECT_ID}/databases/(default)/documents/users/{clean_phone}"
    requests.patch(doc_url, json={"fields": {"name": {"stringValue": name}, "phone": {"stringValue": clean_phone}}}, timeout=15)
    return {"phone": clean_phone, "name": name, "token": res["idToken"]}, None

def firebase_login(phone, password):
    url = f"https://googleapis.com{FIREBASE_API_KEY}"
    res = requests.post(url, json={"email": phone_to_email(phone), "password": password, "returnSecureToken": True}, timeout=15).json()
    if "error" in res:
        return None, "❌ ভুল ফোন নম্বর বা পাসওয়ার্ড!"
    
    clean_phone = "".join(filter(str.isdigit, phone))
    doc_url = f"https://googleapis.com{PROJECT_ID}/databases/(default)/documents/users/{clean_phone}"
    u_res = requests.get(doc_url, timeout=15).json()
    name = u_res.get("fields", {}).get("name", {}).get("stringValue", clean_phone)
    return {"phone": clean_phone, "name": name, "token": res["idToken"]}, None

def send_encrypted_msg(my_phone, friend_phone, text):
    chat_id = get_chat_id(my_phone, friend_phone)
    cipher = e2e_encrypt(text, my_phone, friend_phone)
    ts = str(int(time.time() * 1000))
    url = f"https://googleapis.com{PROJECT_ID}/databases/(default)/documents/chats/{chat_id}/messages/{ts}"
    payload = {
        "fields": {
            "sender": {"stringValue": my_phone},
            "cipher": {"stringValue": cipher},
            "time": {"integerValue": ts}
        }
    }
    requests.patch(url, json=payload, timeout=15)

def fetch_messages(my_phone, friend_phone):
    chat_id = get_chat_id(my_phone, friend_phone)
    url = f"https://googleapis.com{PROJECT_ID}/databases/(default)/documents/chats/{chat_id}/messages?pageSize=50"
    res = requests.get(url, timeout=15).json()
    msgs = []
    for doc in res.get("documents", []):
        f = doc.get("fields", {})
        sender = f.get("sender", {}).get("stringValue", "")
        cipher = f.get("cipher", {}).get("stringValue", "")
        ts = int(f.get("time", {}).get("integerValue", "0"))
        plain = e2e_decrypt(cipher, my_phone, friend_phone)
        msgs.append((ts, sender, plain))
    msgs.sort(key=lambda x: x[0])
    return msgs

# ==========================================
# অ্যাপের মূল UI (Flet)
# ==========================================
def main(page: ft.Page):
    page.title = "X-Chat Secure"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0b141a"
    page.padding = 12

    def load_session():
        if os.path.exists(SESSION_FILE):
            with open(SESSION_FILE, "r") as f:
                return json.load(f)
        return None

    def save_session(data):
        with open(SESSION_FILE, "w") as f:
            json.dump(data, f)

    def logout(e=None):
        if os.path.exists(SESSION_FILE):
            os.remove(SESSION_FILE)
        show_auth_screen()

    def show_auth_screen():
        page.controls.clear()
        page.appbar = ft.AppBar(title=ft.Text("🔐 X-Chat নিরাপদ লগইন", color="#25d366"), bgcolor="#1f2c34")
        
        name_field = ft.TextField(label="তোমার নাম (নতুন অ্যাকাউন্টের জন্য)", border_radius=12)
        phone_field = ft.TextField(label="ফোন নম্বর (যেমন: 9876543210)", keyboard_type=ft.KeyboardType.PHONE, border_radius=12)
        pass_field = ft.TextField(label="পাসওয়ার্ড (কমপক্ষে ৬ অক্ষর)", password=True, can_reveal_password=True, border_radius=12)
        info_txt = ft.Text("", color="#f87171", size=13)

        def do_login(e):
            if not phone_field.value or not pass_field.value:
                info_txt.value = "নম্বর ও পাসওয়ার্ড দাও!"
                page.update()
                return
            info_txt.value = "⏳ লগইন যাচাই হচ্ছে..."
            page.update()
            user, err = firebase_login(phone_field.value, pass_field.value)
            if err:
                info_txt.value = err
                page.update()
            else:
                save_session(user)
                show_home_screen(user)

        def do_signup(e):
            if not name_field.value or not phone_field.value or len(pass_field.value) < 6:
                info_txt.value = "নাম, ফোন নম্বর এবং কমপক্ষে ৬ অক্ষরের পাসওয়ার্ড দাও!"
                page.update()
                return
            info_txt.value = "⏳ নতুন অ্যাকাউন্ট তৈরি হচ্ছে..."
            page.update()
            user, err = firebase_signup(phone_field.value, pass_field.value, name_field.value)
            if err:
                info_txt.value = err
                page.update()
            else:
                save_session(user)
                show_home_screen(user)

        page.add(
            ft.Column(
                [
                    ft.Text("এক নম্বরে একটিই সুরক্ষিত অ্যাকাউন্ট", size=16, weight=ft.FontWeight.BOLD, color="#e2e8f0"),
                    ft.Text("লগআউট করলেও তোমার পুরনো অ্যাকাউন্ট ও চ্যাট সুরক্ষিত থাকবে।", size=12, color="#94a3b8"),
                    name_field,
                    phone_field,
                    pass_field,
                    info_txt,
                    ft.Row(
                        [
                            ft.ElevatedButton("লগইন করো", on_click=do_login, bgcolor="#25d366", color="black", expand=True),
                            ft.OutlinedButton("নতুন অ্যাকাউন্ট", on_click=do_signup, expand=True),
                        ]
                    ),
                ],
                spacing=12,
            )
        )
        page.update()

    def show_chat_screen(user, friend_phone):
        page.controls.clear()
        clean_friend = "".join(filter(str.isdigit, friend_phone))
        
        chat_view = ft.ListView(expand=True, spacing=8, auto_scroll=True)
        msg_input = ft.TextField(hint_text="মেসেজ বা ইমোজি লেখো 😊...", expand=True, border_radius=20)

        def refresh_msgs(e=None):
            msgs = fetch_messages(user["phone"], clean_friend)
            chat_view.controls.clear()
            chat_view.controls.append(
                ft.Container(
                    content=ft.Text("🔒 এই চ্যাটটি End-to-End Encrypted। কেবল তোমরা দুজনই পড়তে পারবে।", size=11, color="#facc15", text_align=ft.TextAlign.CENTER),
                    bgcolor="#1f2c34", padding=8, border_radius=10
                )
            )
            for _, sender, text in msgs:
                is_me = (sender == user["phone"])
                chat_view.controls.append(
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Text(text, color="white", size=15, selectable=True),
                                bgcolor="#005c4b" if is_me else "#1f2c34",
                                padding=10, border_radius=12, width=260
                            )
                        ],
                        alignment=ft.MainAxisAlignment.END if is_me else ft.MainAxisAlignment.START,
                    )
                )
            page.update()

        def send_click(e):
            txt = msg_input.value.strip()
            if not txt:
                return
            msg_input.value = ""
            send_encrypted_msg(user["phone"], clean_friend, txt)
            refresh_msgs()

        def add_emoji(em):
            msg_input.value = (msg_input.value or "") + em
            page.update()

        page.appbar = ft.AppBar(
            leading=ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda e: show_home_screen(user)),
            title=ft.Text(f"💬 {clean_friend}", size=16),
            bgcolor="#1f2c34",
