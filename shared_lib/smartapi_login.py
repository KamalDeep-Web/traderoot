"""SmartAPI login helper using MPIN + TOTP.

Provides `auto_login()` which loads credentials from environment (dotenv)
and performs a login via SmartConnect, returning the SmartConnect instance
and the session data.
"""
from dotenv import load_dotenv
import os
import pyotp
from loguru import logger

load_dotenv()

try:
    from SmartApi.smartConnect import SmartConnect
except Exception:
    SmartConnect = None


def auto_login():
    api_key = os.getenv('SMARTAPI_API_KEY')
    client_code = os.getenv('SMARTAPI_CLIENT_CODE') or os.getenv('SMARTAPI_USERNAME')
    mpin = os.getenv('SMARTAPI_MPIN')
    totp_secret = os.getenv('SMARTAPI_TOTP_SECRET')

    if not SmartConnect:
        raise RuntimeError('SmartApi client library not available')
    if not api_key or not client_code or not mpin:
        raise RuntimeError('Missing SMARTAPI_API_KEY, SMARTAPI_CLIENT_CODE or SMARTAPI_MPIN')

    smart_api = SmartConnect(api_key)

    totp_val = None
    if totp_secret:
        try:
            totp_val = pyotp.TOTP(totp_secret).now()
        except Exception:
            totp_val = None

    session = smart_api.generateSession(client_code, mpin, totp_val)

    logger.info('SMARTAPI_LOGIN_SUCCESS')
    print('SMARTAPI_LOGIN_SUCCESS')

    return smart_api, session
