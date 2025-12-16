import json
import boto3
import logging

bedrock = boto3.client('bedrock-runtime')
logger = logging.getLogger()
logger.setLevel(logging.INFO)

MODEL_ID = "anthropic.claude-3-haiku-20240307-v1:0"

def lambda_handler(event, context):
    try:
        # Input: The CLEANED data from the previous step
        # Structure: { "clean_data": [ { "line_text": "...", "confidence": 99 } ] }
        lines = event.get('clean_data', [])
        
        # CHECK 1: Is the image blank?
        if not lines:
            logger.warning("Validation Failed: No text lines found.")
            return {"is_valid": False, "reason": "No text found in image"}

        # CHECK 2: Confidence Check (Optional, but good to keep)
        # We check the average confidence of the first line
        first_line_conf = lines[0].get('confidence', 0)
        if first_line_conf < 70:
            logger.warning(f"Validation Failed: Low Confidence ({first_line_conf}%)")
            return {"is_valid": False, "reason": "Image too blurry"}

        # CHECK 3: Semantic Check (The AI)
        # Join the clean lines back into a single string
        raw_text = "\n".join([line['line_text'] for line in lines])
        
        system_prompt = """You are a Security Gatekeeper for a medical system.
        Analyze the text and determine if it is a VALID medical prescription or drug label.
        
        CRITERIA:
        - VALID: Contains drug names, dosage, doctor info, or pharmacy instructions.
        - INVALID: Grocery receipts, random notes, book pages, emails, general lists.
        
        Output valid JSON only."""
        
        user_message = f"""Analyze this text:
        <text>
        {raw_text}
        </text>
        
        Return exactly this JSON:
        {{
            "is_valid": boolean,
            "reason": "Short reason",
            "detected_language": "string"
        }}"""

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 300,
            "messages": [{"role": "user", "content": user_message}],
            "system": system_prompt,
            "temperature": 0
        }

        response = bedrock.invoke_model(modelId=MODEL_ID, body=json.dumps(payload))
        result = json.loads(response['body'].read())
        
        ai_content = result['content'][0]['text']
        cleaned_json = ai_content.replace("", "").strip()
        parsed_data = json.loads(cleaned_json)
        
        return parsed_data

    except Exception as e:
        logger.error(f"Validation Error: {str(e)}")
        return {"is_valid": False, "reason": f"System Error: {str(e)}"}
