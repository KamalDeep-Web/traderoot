"""Multi Index Feed Orchestrator

Responsibilities:
- Load token registry from memory/project_brain.json via ProjectBrain
- Build unified subscription list for NIFTY, BANKNIFTY, FINNIFTY, SENSEX, VIX
- Connect to Angel SmartAPI websocket and subscribe
- Route normalized ticks to engine.data_layer.feed_manager.process_tick
"""
from __future__ import annotations
from typing import List, Dict, Any
import os
import time
import threading
import uuid
from loguru import logger
from dotenv import load_dotenv

from brain.project_brain import ProjectBrain

try:
    from SmartApi.smartConnect import SmartConnect
    from SmartApi.smartWebSocketV2 import SmartWebSocketV2
except Exception:
    SmartConnect = None
    SmartWebSocketV2 = None

from engine.data_layer.feed_manager import process_tick
from shared_lib.smartapi_login import auto_login
from core.system_guard import SystemGuard

# Load .env automatically if present
load_dotenv()


INDICES = ["NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX", "VIX"]


def _gather_tokens(brain: ProjectBrain) -> Dict[str, Dict[str, Any]]:
    data = brain.load_project_brain() or {}
    return data.get('modules', {}).get('token_registry', {})


def _build_subscription_lists(token_registry: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Map: spot -> exchangeType 1 (NSE CM), futures -> exchangeType 2 (NSE FO)
    exch_map = {1: [], 2: []}
    for idx in INDICES:
        entry = token_registry.get(idx, {})
        spot = entry.get('spot_token')
        fut = entry.get('futures_token')
        if spot:
            exch_map[1].append(str(spot))
        if fut:
            exch_map[2].append(str(fut))

    # Build token_list structure expected by SmartWebSocketV2.subscribe
    token_list = []
    for ex, toks in exch_map.items():
        if toks:
            token_list.append({'exchangeType': ex, 'tokens': toks})
    return token_list


class FeedOrchestrator:
    def __init__(self):
        self.pb = ProjectBrain()
        self.token_registry = _gather_tokens(self.pb)
        self.token_list = _build_subscription_lists(self.token_registry)
        self.indices_active = [i for i in INDICES if i in self.token_registry]
        self.ws = None
        self.ws_thread = None
        self.status = 'stopped'

    def _resolve_credentials(self):
        # Prefer explicit env vars (set these in your environment)
        api_key = os.environ.get('SMARTAPI_API_KEY')
        client_code = os.environ.get('SMARTAPI_CLIENT_CODE') or os.environ.get('SMARTAPI_USERNAME')
        auth_token = os.environ.get('SMARTAPI_AUTH_TOKEN')
        feed_token = os.environ.get('SMARTAPI_FEED_TOKEN')
        mpin = os.environ.get('SMARTAPI_MPIN')
        totp_secret = os.environ.get('SMARTAPI_TOTP_SECRET')

        return {
            'api_key': api_key,
            'client_code': client_code,
            'auth_token': auth_token,
            'feed_token': feed_token,
            'mpin': mpin,
            'totp_secret': totp_secret,
        }

    def _on_data(self, wsapp, parsed_message):
        # Normalize tick and forward
        token = parsed_message.get('token')
        ltp = parsed_message.get('last_traded_price')
        volume = parsed_message.get('volume_trade_for_the_day') or parsed_message.get('last_traded_quantity')
        timestamp = parsed_message.get('exchange_timestamp') or int(time.time() * 1000)

        tick = {
            'timestamp': int(timestamp),
            'token': token,
            'ltp': ltp,
            'volume': volume,
            'raw': parsed_message,
        }
        try:
            process_tick(token, tick)
        except Exception as e:
            logger.exception('process_tick failed: {}', e)

    def start(self):
        report = {'indices_active': self.indices_active, 'tokens_subscribed': 0, 'websocket_status': 'stopped'}

        if not SmartConnect or not SmartWebSocketV2:
            report['websocket_status'] = 'smartapi-client-missing'
            logger.error('SmartApi client not available in environment')
            return report

        creds = self._resolve_credentials()
        api_key = creds.get('api_key')
        client_code = creds.get('client_code')
        auth_token = creds.get('auth_token')
        feed_token = creds.get('feed_token')

        # If we don't have auth & feed tokens, attempt login using shared_lib.auto_login
        if not (auth_token and feed_token):
            try:
                smart_api, session = auto_login()
                # session expected to contain jwtToken
                auth_token = session['data']['jwtToken'] if session and session.get('data') else None
                # feed token usually retrieved from smart_api
                try:
                    feed_token = smart_api.getfeedToken()
                except Exception:
                    feed_token = None
            except Exception as e:
                report['websocket_status'] = 'login-failed'
                logger.exception('auto_login failed: {}', e)
                return report

        # create websocket client
        try:
            self.ws = SmartWebSocketV2(auth_token, api_key, client_code, feed_token)
            # bind callbacks
            self.ws.on_data = self._on_data
        except Exception as e:
            report['websocket_status'] = 'init-failed'
            logger.exception('Failed to init SmartWebSocketV2: {}', e)
            return report

        # Start websocket in background thread
        def _run_ws():
            try:
                self.ws.connect()
            except Exception as e:
                logger.exception('Websocket run failed: {}', e)

        self.ws_thread = threading.Thread(target=_run_ws, daemon=True)
        self.ws_thread.start()

        # small delay to allow connection setup
        time.sleep(1)

        # Subscribe LTP (mode=1)
        if self.token_list:
            correlation_id = uuid.uuid4().hex[:10]
            try:
                self.ws.subscribe(correlation_id, 1, self.token_list)
                report['tokens_subscribed'] = sum(len(x.get('tokens', [])) for x in self.token_list)
                report['websocket_status'] = 'connected'
            except Exception as e:
                report['websocket_status'] = 'subscribe-failed'
                logger.exception('Subscribe failed: {}', e)
        else:
            report['websocket_status'] = 'no-tokens'

        self.status = report['websocket_status']
        logger.info('FEED_ORCHESTRATOR_START')
        for idx in self.indices_active:
            logger.info('- {}', idx)
        logger.info('Total tokens subscribed: {}', report.get('tokens_subscribed', 0))

        return report

    def stop(self):
        if self.ws:
            try:
                self.ws.close_connection()
            except Exception:
                pass
        self.status = 'stopped'


def run_as_script():
    fo = FeedOrchestrator()
    report = fo.start()
    print('\nFEED_ORCHESTRATOR_REPORT\n')
    print('indices_active:', report.get('indices_active'))
    print('tokens_subscribed:', report.get('tokens_subscribed'))
    print('websocket_status:', report.get('websocket_status'))


def start_feed():
    """Convenience entrypoint for starting the feed from scripts/start_engine.py"""
    print('ENGINE_STARTUP')
    # initialize system guard before starting the feed
    try:
        SystemGuard.initialize_guard()
    except Exception as e:
        logger.warning('SystemGuard failed during initialization: {}', e)
    fo = FeedOrchestrator()
    report = fo.start()
    # Startup summary
    print('\nENGINE_STARTUP_SUMMARY')
    print('SmartAPI login:', 'SUCCESS' if report.get('websocket_status') not in ('missing-credentials','login-failed','smartapi-client-missing') else 'FAILED')
    print('Websocket status:', report.get('websocket_status'))
    print('Tokens loaded:', report.get('tokens_subscribed'))
    return report


if __name__ == '__main__':
    run_as_script()
