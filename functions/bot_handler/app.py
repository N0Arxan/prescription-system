import json
import os
import boto3
import urllib3
import logging

# Initialize clients
s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
http = urllib3.PoolManager()

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Environment Variables
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
BUCKET_NAME = os.environ.get('BUCKET_NAME')
USERS_TABLE_NAME = os.environ.get('USERS_TABLE_NAME')
TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

def send_telegram_message(chat_id, text):
    """Sends a text message to a Telegram user."""
    url = f"{TELEGRAM_API_URL}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text
    }
    try:
        http.request('POST', url, body=json.dumps(payload), headers={'Content-Type': 'application/json'})
    except Exception as e:
        logger.error(f"Failed to send message: {e}")

def get_telegram_file_path(file_id):
    """Gets the file path from Telegram API."""
    url = f"{TELEGRAM_API_URL}/getFile?file_id={file_id}"
    response = http.request('GET', url)
    data = json.loads(response.data.decode('utf-8'))
    if data.get('ok'):
        return data['result']['file_path']
    return None

def download_and_upload_file(file_path, user_id, file_id):
    """Downloads file from Telegram and uploads to S3."""
    file_url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{file_path}"
    
    # Download
    response = http.request('GET', file_url)
    if response.status != 200:
        logger.error("Failed to download file from Telegram")
        return False

    # Upload to S3
    # Key Structure: uploads/{user_id}/{file_id}.jpg
    s3_key = f"uploads/{user_id}/{file_id}.jpg"
    s3.put_object(
        Bucket=BUCKET_NAME,
        Key=s3_key,
        Body=response.data
    )
    return True

def save_user(user_id, chat_id, first_name):
    """Saves or updates user info in DynamoDB."""
    table = dynamodb.Table(USERS_TABLE_NAME)
    table.put_item(
        Item={
            'user_id': str(user_id),
            'chat_id': str(chat_id),
            'first_name': first_name or "Unknown"
        }
    )

def lambda_handler(event, context):
    try:
        body = json.loads(event['body'])
        
        # Check if it's a message
        if 'message' not in body:
            return {'statusCode': 200}
            
        message = body['message']
        chat_id = message['chat']['id']
        user_id = message['from']['id']
        first_name = message['from'].get('first_name', '')
        
        # 1. Save/Update User
        save_user(user_id, chat_id, first_name)

        # 2. Check for Photo
        if 'photo' in message:
            # Telegram sends multiple sizes, take the last one (largest)
            photo = message['photo'][-1]
            file_id = photo['file_id']
            
            send_telegram_message(chat_id, "📸 Image received! Downloading...")
            
            # Get File Path
            file_path = get_telegram_file_path(file_id)
            if file_path:
                # Upload to S3 -> Triggers Step Function
                success = download_and_upload_file(file_path, user_id, file_id)
                if success:
                    send_telegram_message(chat_id, "✅ Uploaded! Analyzing prescription... 🧠")
                else:
                    send_telegram_message(chat_id, "❌ Error downloading image.")
            else:
                send_telegram_message(chat_id, "❌ Could not get file info.")

        elif 'text' in message:
            text = message['text']
            if text == "/start":
                send_telegram_message(chat_id, f"Hello {first_name}! 👋\nSend me a photo of your prescription to get started.")
            else:
                send_telegram_message(chat_id, "Please send me a photo of a prescription.")
                
        return {'statusCode': 200}

    except Exception as e:
        logger.error(f"Error: {e}")
        return {'statusCode': 500}
