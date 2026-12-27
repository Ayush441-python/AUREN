#!/usr/bin/env python3

import requests
import json
import os
import time
from backoff import on_exception, expo
from requests.exceptions import RequestException

# Configuration
API_URL = 'https://auren-api-8yrq.onrender.com/risk'
STATE_FILE = 'state.json'
DELTA_THRESHOLD = 10
DISCORD_WEBHOOK_URL = os.getenv('DISCORD_WEBHOOK_URL')

# Load previous state
try:
    with open(STATE_FILE, 'r') as f:
        previous_state = json.load(f)
except FileNotFoundError:
    previous_state = {}

# Function to fetch risk score with retry
@on_exception(expo, RequestException, max_time=30)
def fetch_risk_score():
    response = requests.post(API_URL)
    response.raise_for_status()
    return response.json()

# Main function
if __name__ == '__main__':
    current_state = fetch_risk_score()
    score_changed = current_state['score'] != previous_state.get('score', None)
    level_changed = current_state['level'] != previous_state.get('level', None)
    score_delta = abs(current_state['score'] - previous_state.get('score', 0))

    if score_changed or level_changed or score_delta >= DELTA_THRESHOLD:
        if DISCORD_WEBHOOK_URL:
            payload = {
                'content': f'Risk Alert: Score changed from {previous_state.get(