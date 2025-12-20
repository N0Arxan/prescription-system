# 💊 Prescription Adherence System

An intelligent **serverless prescription management system** built on AWS that uses **AI (Amazon Bedrock)** to extract and analyze medication information from prescription images sent via **Telegram Bot**.

---

## 📋 Table of Contents

- [Overview](#overview)
- [How It Works](#how-it-works)
- [AWS Services Used](#aws-services-used)
- [DynamoDB Schema](#dynamodb-schema)
- [Step Functions Workflow](#step-functions-workflow)
- [Lambda Functions](#lambda-functions)
- [Telegram Bot Integration](#telegram-bot-integration)
- [Deployment](#deployment)
- [Configuration](#configuration)
- [Project Structure](#project-structure)

---

## 🎯 Overview

This system allows users to:

1. **Send prescription photos** via Telegram
2. **Automatically extract text** using AWS Textract (OCR)
3. **Validate** if the image is a legitimate prescription using AI
4. **Extract medication details** (drug names, dosages, schedules) using Claude AI
5. **Store prescription data** in DynamoDB
6. **Receive instant notifications** with medication summaries back on Telegram

---

## 🔄 How It Works

### User Journey

1. User opens the Telegram bot and sends `/start` to receive a welcome message
2. User takes a photo of their prescription and sends it to the bot
3. Bot acknowledges with "📸 Image received! Analyzing... 🧠"
4. The system processes the image through multiple AI-powered stages
5. User receives a formatted message with all extracted medications, dosages, and safety information

### Technical Processing Steps

**Step 1: Image Upload**
- User sends a photo to the Telegram bot
- The Bot Handler Lambda receives the webhook, downloads the image from Telegram servers, saves the user info to DynamoDB, and uploads the image to S3

**Step 2: EventBridge Trigger**
- When an image is uploaded to S3, EventBridge detects the "Object Created" event and automatically starts the Step Functions workflow

**Step 3: Text Extraction (Cleaner Lambda)**
- AWS Textract performs OCR on the prescription image
- Extracts all text lines with confidence scores
- Outputs clean, structured text data

**Step 4: Validation (Validation Lambda)**
- Checks if any text was extracted (rejects blank images)
- Verifies confidence scores meet minimum threshold
- Uses Claude AI to semantically determine if the content is actually a medical prescription (rejects receipts, random notes, etc.)

**Step 5: AI Analysis (AI Analysis Lambda)**
- Sends the validated text to Claude AI
- Extracts all medications found: drug names, dosages, interval hours, and safety labels
- Generates unique IDs for each prescription entry

**Step 6: Save to Database**
- The Step Functions Map state iterates over each extracted medication
- Each medication is saved as a separate item in the Prescriptions DynamoDB table

**Step 7: Notification (Notifier Lambda)**
- Looks up the user's Telegram chat ID from the Users table
- Formats all prescription data into a readable Markdown message
- Sends the results back to the user on Telegram

---

## ☁️ AWS Services Used

| Service | Purpose |
|---------|---------|
| **AWS Lambda** | Serverless compute for all business logic (5 functions) |
| **Amazon S3** | Storage for uploaded prescription images |
| **Amazon DynamoDB** | NoSQL database for users and prescriptions |
| **AWS Step Functions** | Orchestration of the prescription processing workflow |
| **Amazon Textract** | OCR - Extract text from prescription images |
| **Amazon Bedrock** | AI/ML - Claude 3 Haiku for validation and medication extraction |
| **Amazon EventBridge** | Event-driven trigger when images are uploaded to S3 |
| **Amazon API Gateway** | REST API endpoint for Telegram webhook |
| **Amazon CloudWatch Logs** | Logging and monitoring for all components |

---

## 🗄️ DynamoDB Schema

### Users Table

Stores Telegram user information for notification purposes.

- **Partition Key:** `user_id` (String) - The Telegram User ID

| Attribute | Type | Description |
|-----------|------|-------------|
| `user_id` | String | Telegram User ID (Primary Key) |
| `chat_id` | String | Telegram Chat ID for sending messages |
| `first_name` | String | User's first name from Telegram |

### Prescriptions Table

Stores all extracted medication information.

- **Partition Key:** `user_id` (String) - The Telegram User ID
- **Sort Key:** `prescription_id` (String) - Unique identifier for each medication

| Attribute | Type | Description |
|-----------|------|-------------|
| `user_id` | String | Telegram User ID (Partition Key) |
| `prescription_id` | String | Unique drug ID like "Amox_a1b2" (Sort Key) |
| `drug_name` | String | Name of the medication |
| `dosage` | String | Dosage amount (e.g., "500mg") |
| `interval_hours` | Number | Hours between doses |
| `ai_safety_label` | String | AI-generated safety advice |
| `status` | String | Prescription status ("ACTIVE") |
| `validation_check` | String | Validation result ("PASSED") |

### Table Relationship

**One User → Many Prescriptions:** Each user can have multiple prescription records. The `user_id` field links the two tables, allowing the system to look up a user's chat ID when sending notifications and to query all prescriptions for a specific user.

---

## ⚙️ Step Functions Workflow

The workflow is defined in `statemachine.asl.json` and orchestrates the entire prescription processing pipeline.

### States

| State | Type | Description |
|-------|------|-------------|
| `ExtractAndClean` | Task | Invokes Cleaner Lambda to extract text using AWS Textract |
| `ValidateContent` | Task | Invokes Validation Lambda to check if it's a real prescription |
| `IsPrescriptionValid` | Choice | Branches based on the `is_valid` boolean from validation |
| `ExtractData` | Task | Invokes AI Analysis Lambda to extract medication details |
| `ProcessPrescriptions` | Map | Iterates over each medication and saves to DynamoDB |
| `SaveToDynamoDB` | Task | Direct DynamoDB PutItem to store each prescription |
| `NotifyUser` | Task | Invokes Notifier Lambda to send Telegram message |
| `RejectInvalidDoc` | Fail | Terminal state when document is not a valid prescription |
| `ErrorNotification` | Fail | Terminal state for system errors |

### Error Handling

- If any error occurs during extraction, the workflow catches it and transitions to `ErrorNotification`
- If validation determines the document is not a prescription, it transitions to `RejectInvalidDoc`
- Both failure states stop the workflow and log the error

---

## 🔧 Lambda Functions

### 1. Bot Handler (`functions/bot_handler/app.py`)

**Purpose:** Handle incoming Telegram webhook requests

**Trigger:** API Gateway POST `/webhook`

**What it does:**
- Parses incoming Telegram messages
- Saves/updates user info in UsersTable (user_id, chat_id, first_name)
- When a photo is received: downloads from Telegram, uploads to S3
- Sends acknowledgment messages to the user

**Environment Variables:** `TELEGRAM_TOKEN`, `BUCKET_NAME`, `USERS_TABLE_NAME`

### 2. Cleaner (`functions/cleaner/app.py`)

**Purpose:** Extract and clean text from prescription images

**Trigger:** Step Functions

**What it does:**
- Calls AWS Textract `DetectDocumentText` API
- Parses response blocks (WORD and LINE types)
- Builds clean line structures with text, confidence scores, and word lists
- Passes the S3 key along for user identification in later steps

**Output:** `{ "clean_data": [...], "s3_key": "uploads/user_id/image.jpg" }`

### 3. Validation (`functions/validation/app.py`)

**Purpose:** Validate if the image contains a real prescription

**Trigger:** Step Functions

**What it does:**
- **Check 1:** Rejects if no text was extracted (blank image)
- **Check 2:** Rejects if confidence score is below 70% (blurry image)
- **Check 3:** Uses Claude AI to semantically analyze if the content is a medical prescription vs grocery receipt, random note, etc.

**Output:** `{ "is_valid": true/false, "reason": "...", "detected_language": "..." }`

### 4. AI Analysis (`functions/ai_analysis/app.py`)

**Purpose:** Extract medication details using AI

**Trigger:** Step Functions

**What it does:**
- Extracts user_id from the S3 key path
- Sends the cleaned text to Claude AI with a specialized prompt
- Parses the AI response to extract all medications
- Generates unique prescription IDs for each drug
- Adds status and validation fields

**Output:** `{ "prescriptions": [{ "user_id", "prescription_id", "drug_name", "dosage", "interval_hours", "ai_safety_label", "status", "validation_check" }, ...] }`

### 5. Notifier (`functions/notifier/app.py`)

**Purpose:** Send prescription results back to user via Telegram

**Trigger:** Step Functions

**What it does:**
- Gets the user_id from the first prescription in the list
- Looks up the chat_id from the Users table
- Formats all prescriptions into a nice Markdown message
- Sends the message via Telegram API

**Message Example:**
```
💊 *Prescription Analysis Complete* 💊

*Drug:* Amoxicillin
*Dosage:* 500mg
*Schedule:* Every 8 hours
*Safety:* _Take with food_
-----------------------------
I have saved these to your reminders! ⏰
```

---

## 🤖 Telegram Bot Integration

### Setting Up the Bot

1. Open Telegram and search for [@BotFather](https://t.me/botfather)
2. Send `/newbot` and follow the prompts to create your bot
3. Copy the **API Token** provided
4. Update `TELEGRAM_TOKEN` in `template.yaml` with your token

### Register Webhook

After deploying the application, you need to tell Telegram where to send messages. Run this command (replace the placeholders):

```bash
curl "https://api.telegram.org/bot<YOUR_TOKEN>/setWebhook?url=<API_GATEWAY_URL>/webhook"
```

The API Gateway URL is provided in the deployment outputs as `BotWebhookUrl`.

### Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message with instructions |
| *Send Photo* | Upload a prescription image for analysis |

---

## 🚀 Deployment

### Prerequisites

- AWS CLI configured with appropriate credentials
- AWS SAM CLI installed
- Python 3.9+
- A Telegram Bot Token (from BotFather)

### Deploy Commands

```bash
# Build the application
sam build

# Deploy (first time - guided setup)
sam deploy --guided

# Deploy (subsequent times)
sam deploy
```

### Configuration File (`samconfig.toml`)

```toml
[default.deploy.parameters]
stack_name = "prescription-system"
resolve_s3 = true
s3_prefix = "prescription-system"
region = "us-east-1"
capabilities = "CAPABILITY_IAM"
```

---

## ⚙️ Configuration

### Environment Variables

| Variable | Used By | Description |
|----------|---------|-------------|
| `TELEGRAM_TOKEN` | Bot Handler, Notifier | Telegram Bot API Token from BotFather |
| `BUCKET_NAME` | Bot Handler | Name of the S3 bucket for storing images |
| `USERS_TABLE_NAME` | Bot Handler, Notifier | Name of the DynamoDB Users table |

### AI Model

The system uses **Claude 3 Haiku** (`anthropic.claude-3-haiku-20240307-v1:0`) via Amazon Bedrock for:
- **Validation:** Determining if content is a legitimate prescription
- **Extraction:** Parsing medication names, dosages, schedules, and safety information

---

## 📁 Project Structure

```
prescription-system/
├── template.yaml              # AWS SAM template (all infrastructure)
├── statemachine.asl.json      # Step Functions state machine definition
├── samconfig.toml             # SAM deployment configuration
├── README.md                  # This documentation
└── functions/
    ├── bot_handler/
    │   └── app.py             # Telegram webhook handler
    ├── cleaner/
    │   └── app.py             # Textract OCR processor
    ├── validation/
    │   └── app.py             # AI content validator
    ├── ai_analysis/
    │   └── app.py             # AI medication extractor
    └── notifier/
        └── app.py             # Telegram notification sender
```

---

## 📝 License

MIT License

---
## ❤️ Acknowledgements

Built with ❤️ using AWS Serverless technologies
