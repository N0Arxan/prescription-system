import json
import os
import boto3
import urllib3
import logging

dynamodb = boto3.resource('dynamodb')
http = urllib3.PoolManager()

logger = logging.getLogger()
logger.setLevel(logging.INFO)

TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
USERS_TABLE_NAME = os.environ.get('USERS_TABLE_NAME')
TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

def get_user_chat_id(user_id):
    """Fetches the Telegram Chat ID for a given User ID."""
    table = dynamodb.Table(USERS_TABLE_NAME)
    response = table.get_item(Key={'user_id': str(user_id)})
    return response.get('Item', {}).get('chat_id')

def send_telegram_message(chat_id, text):
    """Sends a formatted message to the user."""
    url = f"{TELEGRAM_API_URL}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown"
    }
    try:
        response = http.request('POST', url, body=json.dumps(payload), headers={'Content-Type': 'application/json'})
        if response.status != 200:
            logger.error(f"Telegram Error: {response.data}")
    except Exception as e:
        logger.error(f"Network Error: {e}")

def format_prescription_message(prescriptions):
    """Formats the list of drugs into a nice message."""
    if not prescriptions:
        return "No medications were found in that image. Please try again."

    msg = "💊 *Prescription Analysis Complete* 💊\n\n"
    
    for drug in prescriptions:
        name = drug.get('drug_name', 'Unknown')
        dose = drug.get('dosage', 'N/A')
        interval = drug.get('interval_hours', '?')
        safety = drug.get('ai_safety_label', 'None')
        
        msg += f"*Drug:* {name}\n"
        msg += f"*Dosage:* {dose}\n"
        msg += f"*Schedule:* Every {interval} hours\n"
        msg += f"*Safety:* _{safety}_\n"
        msg += "-----------------------------"
    
    msg += "\nI have saved these to your reminders! ⏰"
    return msg

def lambda_handler(event, context):
    try:
        # Event should contain the list of prescriptions from the previous step
        # Input structure from Step Function: { "prescriptions": [...] }
        prescriptions = event.get('prescriptions', [])
        
        if not prescriptions:
            logger.info("No prescriptions to notify.")
            return event

        # Get User ID from the first prescription (they all belong to the same user)
        user_id = prescriptions[0].get('user_id')
        
        if not user_id:
            logger.error("No User ID found in prescription data.")
            return event

        # Lookup Chat ID
        chat_id = get_user_chat_id(user_id)
        
        if chat_id:
            message_text = format_prescription_message(prescriptions)
            send_telegram_message(chat_id, message_text)
        else:
            logger.error(f"Could not find Chat ID for User: {user_id}")

        return event

    except Exception as e:
        logger.error(f"Notifier Error: {e}")
        raise e
