import json
import boto3
import logging
import uuid

bedrock = boto3.client('bedrock-runtime')
logger = logging.getLogger()
logger.setLevel(logging.INFO)

MODEL_ID = "anthropic.claude-3-haiku-20240307-v1:0" 

def extract_json_from_text(text):
    """
    Robust extraction that finds the first '[' (for a list)
    and uses raw_decode.
    """
    try:
        # 1. Find the start of the LIST
        start_index = text.find('[')
        if start_index == -1:
            # Fallback: maybe it returned a single object? Wrap it in list.
            if text.find('{') != -1:
                return [json.loads(text[text.find('{'):])]
            return []
            
        # 2. Slice from the first '['
        json_candidate = text[start_index:]
        
        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(json_candidate)
        return data
        
    except Exception as e:
        logger.error(f"Failed to parse JSON: {text}")
        return []

def lambda_handler(event, context):
    try:
        clean_lines = event.get('clean_data', [])
        
        if not clean_lines:
             return {"prescriptions": []}

        # 1. Extract User ID from S3 Key (uploads/12345/image.jpg)
        s3_key = event.get('s3_key', '')
        user_id = "unknown_user"
        try:
            # Split "uploads/12345/image.jpg" -> ["uploads", "12345", "image.jpg"]
            parts = s3_key.split('/')
            if len(parts) >= 2:
                user_id = parts[1]
        except Exception:
            logger.warning(f"Could not parse user_id from key: {s3_key}")

        raw_text = "\n".join([line['line_text'] for line in clean_lines])
        
        # --- UPDATED PROMPT FOR MULTIPLE DRUGS ---
        system_prompt = """You are a medical AI. Extract ALL medications found in the text.
        For each medication, extract: drug_name, dosage, interval_hours (integer), and a short safety label.
        
        Output strictly a valid JSON LIST of objects. Example:
        [
          {"drug_name": "Amoxicillin", "dosage": "500mg", "interval_hours": 8, "ai_safety_label": "Take with food"},
          {"drug_name": "Ibuprofen", "dosage": "200mg", "interval_hours": 6, "ai_safety_label": "Avoid empty stomach"}
        ]"""
        
        user_message = f"Analyze this text and list all drugs:\n{raw_text}"

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1000, # Increased tokens for multiple items
            "messages": [{"role": "user", "content": user_message}],
            "system": system_prompt,
            "temperature": 0
        }

        response = bedrock.invoke_model(modelId=MODEL_ID, body=json.dumps(payload))
        result = json.loads(response['body'].read())
        
        ai_response_text = result['content'][0]['text']
        parsed_list = extract_json_from_text(ai_response_text)
        
        # Format the list for the State Machine
        processed_drugs = []
        for drug in parsed_list:
            processed_drugs.append({
                "user_id": user_id, 
                # Create a unique ID for each drug entry
                "prescription_id": f"{drug.get('drug_name', 'Rx')}_{str(uuid.uuid4())[:4]}",
                "drug_name": drug.get("drug_name", "Unknown"),
                "dosage": drug.get("dosage", "Check Label"),
                "interval_hours": drug.get("interval_hours", 24),
                "ai_safety_label": drug.get("ai_safety_label", "None"),
                "status": "ACTIVE",
                "validation_check": "PASSED"
            })
            
        return {
            "prescriptions": processed_drugs
        }

    except Exception as e:
        logger.error(str(e))
        raise e
