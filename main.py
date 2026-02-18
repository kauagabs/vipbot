import os
import requests
from fastapi import FastAPI, Request
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ENV VARS (você vai colocar no Render depois)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
MP_TOKEN = os.getenv("MP_TOKEN", "")
VIP_LINK = os.getenv("VIP_LINK", "")

app = FastAPI()
bot = Bot(token=BOT_TOKEN)

# memória simples (sem banco) pra mapear pagamento -> chat_id
payments = {}

def criar_pix(valor: float, descricao: str = "VIP"):
    url = "https://api.mercadopago.com/v1/payments"
    headers = {
        "Authorization": f"Bearer {MP_TOKEN}",
        "Content-Type": "application/json",
    }
    data = {
        "transaction_amount": float(valor),
        "description": descricao,
        "payment_method_id": "pix",
        "payer": {
            "email": "cliente@email.com"
        }
    }
    r = requests.post(url, json=data, headers=headers, timeout=30)
    r.raise_for_status()
    return r.json()

def consultar_pagamento(payment_id: str):
    url = f"https://api.mercadopago.com/v1/payments/{payment_id}"
    headers = {"Authorization": f"Bearer {MP_TOKEN}"}
    r = requests.get(url, headers=headers, timeout=30)
    r.raise_for_status()
    return r.json()

@app.get("/")
async def health():
    return {"ok": True}

# Webhook do Telegram
@app.post("/tg")
async def telegram_webhook(req: Request):
    data = await req.json()

    # Mensagem normal
    if "message" in data and data["message"].get("text"):
        chat_id = data["message"]["chat"]["id"]

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="COMPRAR VIP (PIX)", callback_data="comprar_vip")]
            ]
        )
        await bot.send_message(chat_id, "Clique para gerar o Pix:", reply_markup=kb)
        return {"ok": True}

    # Clique no botão
    if "callback_query" in data:
        cq = data["callback_query"]
        chat_id = cq["message"]["chat"]["id"]
        cb_data = cq.get("data", "")

        if cb_data == "comprar_vip":
            pix = criar_pix(30.0, "VIP Mensal")
            payment_id = str(pix.get("id"))

            # guardar quem gerou esse pagamento
            if payment_id:
                payments[payment_id] = chat_id

            tx = pix.get("point_of_interaction", {}).get("transaction_data", {})
            copia_cola = tx.get("qr_code", "")

            if not copia_cola:
                await bot.send_message(chat_id, "Não consegui gerar o Pix agora. Tente novamente.")
                return {"ok": True}

            await bot.send_message(chat_id, f"Pix copia e cola:\n\n{copia_cola}\n\nAssim que pagar, eu libero automaticamente.")
        return {"ok": True}

    return {"ok": True}

# Webhook do Mercado Pago
@app.post("/mp")
async def mercadopago_webhook(req: Request):
    data = await req.json()

    payment_id = None
    if isinstance(data, dict):
        # formato comum: {"type":"payment","data":{"id":"123"}}
        if "data" in data and isinstance(data["data"], dict) and "id" in data["data"]:
            payment_id = str(data["data"]["id"])
        # às vezes vem "id" direto
        elif "id" in data:
            payment_id = str(data["id"])

    if not payment_id:
        return {"ok": True}

    try:
        payment = consultar_pagamento(payment_id)
    except Exception:
        return {"ok": True}

    status = payment.get("status", "")
    if status == "approved":
        chat_id = payments.get(payment_id)
        if chat_id:
            await bot.send_message(chat_id, f"Pagamento aprovado ✅\n\nAqui está seu link VIP:\n{VIP_LINK}")

    return {"ok": True}
