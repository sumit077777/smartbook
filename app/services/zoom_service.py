import base64
import json
import requests
import time
from datetime import datetime, timezone, timedelta
from flask import current_app


ZOOM_API_BASE = 'https://api.zoom.us/v2'
ZOOM_OAUTH_URL = 'https://zoom.us/oauth/token'

# Module-level token cache — S2S tokens last 1 hour, shared across all requests
_token_cache = {'token': None, 'expires_at': None, 'uid': None}


def get_s2s_access_token():
    """
    Get an access token via Server-to-Server OAuth.
    Caches the token and the uid decoded from the JWT until 5 minutes before expiry.
    """
    now = datetime.now(timezone.utc)

    if (
        _token_cache['token']
        and _token_cache['expires_at']
        and now < _token_cache['expires_at'] - timedelta(minutes=5)
    ):
        return _token_cache['token'], _token_cache['uid']

    client_id = current_app.config['ZOOM_CLIENT_ID']
    client_secret = current_app.config['ZOOM_CLIENT_SECRET']
    account_id = current_app.config['ZOOM_ACCOUNT_ID']

    response = requests.post(
        ZOOM_OAUTH_URL,
        auth=(client_id, client_secret),
        params={'grant_type': 'account_credentials', 'account_id': account_id},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    token = data['access_token']

    # Decode uid from JWT payload (no signature verification needed here)
    try:
        part = token.split('.')[1]
        part += '=' * (4 - len(part) % 4)
        uid = json.loads(base64.b64decode(part)).get('uid', 'me')
    except Exception:
        uid = 'me'

    _token_cache['token'] = token
    _token_cache['uid'] = uid
    _token_cache['expires_at'] = now + timedelta(seconds=data['expires_in'])
    return token, uid


def create_zoom_meeting(host_user, topic, start_time, duration_minutes, max_retries=3):
    """
    Create a scheduled Zoom meeting using Server-to-Server OAuth.
    host_user is kept in the signature for call-site compatibility but
    the token comes from the S2S account credentials, not the user.
    """
    try:
        token, uid = get_s2s_access_token()
    except Exception as e:
        current_app.logger.error('Zoom S2S token fetch failed: %s', e)
        return None

    payload = {
        'topic': topic,
        'type': 2,  # Scheduled
        'start_time': start_time.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'duration': duration_minutes,
        'timezone': 'UTC',
        'settings': {
            'host_video': True,
            'participant_video': True,
            'waiting_room': True,
            'auto_recording': 'none',
        },
    }

    for attempt in range(max_retries):
        try:
            response = requests.post(
                f'{ZOOM_API_BASE}/users/{uid}/meetings',
                headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
                json=payload,
                timeout=15,
            )

            if not response.ok:
                try:
                    zoom_error = response.json()
                except Exception:
                    zoom_error = response.text
                current_app.logger.error(
                    'Zoom API error (attempt %d/%d) — status %s: %s',
                    attempt + 1, max_retries, response.status_code, zoom_error,
                )
                if response.status_code < 500:
                    raise ValueError(f"Zoom {response.status_code}: {zoom_error}")

            response.raise_for_status()
            data = response.json()
            return {
                'meeting_id': str(data['id']),
                'join_url': data['join_url'],
                'password': data.get('password', ''),
            }

        except ValueError:
            raise
        except requests.RequestException as e:
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)
            else:
                current_app.logger.error('Zoom API failed after %d attempts: %s', max_retries, e)
                return None

    return None
