import json
import boto3
import logging

textract = boto3.client('textract')
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    try:
        # Get bucket and key from the event input
        # Step Functions will pass { "detail": { "bucket": { "name": ... }, "object": { "key": ... } } }
        bucket = event.get('detail', {}).get('bucket', {}).get('name')
        key = event.get('detail', {}).get('object', {}).get('key')
        
        if not bucket or not key:
            raise ValueError("Missing bucket or key in input")

        logger.info(f"Extracting text from {bucket}/{key}")

        # 1. Call Textract DIRECTLY inside Lambda (Bypasses State Machine 256KB limit)
        response = textract.detect_document_text(
            Document={'S3Object': {'Bucket': bucket, 'Name': key}}
        )
        
        raw_blocks = response.get('Blocks', [])
        
        # 2. Map Words for fast lookup
        word_map = {
            b['Id']: b['Text'] 
            for b in raw_blocks 
            if b['BlockType'] == 'WORD'
        }

        clean_lines = []

        # 3. Build Lines (The Cleaning Logic)
        for block in raw_blocks:
            if block['BlockType'] == 'LINE':
                line_item = {
                    "line_text": block.get('Text', ''),
                    "confidence": block.get('Confidence', 0),
                    "words": []
                }
                
                if 'Relationships' in block:
                    for rel in block['Relationships']:
                        if rel['Type'] == 'CHILD':
                            for kid_id in rel['Ids']:
                                if kid_id in word_map:
                                    line_item["words"].append(word_map[kid_id])
                
                clean_lines.append(line_item)

        logger.info(f"Cleaned {len(clean_lines)} lines of text.")

        # 4. Return ONLY the clean data
        return {
            "clean_data": clean_lines,
            "s3_key": key # Pass this along for the AI step later
        }

    except Exception as e:
        logger.error(f"Error: {str(e)}")
        raise e
