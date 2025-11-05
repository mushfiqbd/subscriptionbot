# কিভাবে Message পাঠাবেন (How to Send Messages)

## 📱 Message পাঠানোর দুটি উপায়:

### 1️⃣ **তাত্ক্ষণিক Message পাঠানো (Send Immediate Message)**

API endpoint ব্যবহার করে:

```bash
POST /api/subscribers/<subscriber_id>/send-sms
Content-Type: application/json

{
  "message": "আপনার message এখানে"
}
```

**উদাহরণ (cURL):**
```bash
curl -X POST http://localhost:5000/api/subscribers/1/send-sms \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello! This is a test message."}'
```

**Python Example:**
```python
import requests

response = requests.post(
    'http://localhost:5000/api/subscribers/1/send-sms',
    json={'message': 'আপনার message'}
)
print(response.json())
```

### 2️⃣ **Scheduled Message (নির্দিষ্ট সময়ে পাঠানো)**

API endpoint ব্যবহার করে:

```bash
POST /api/subscribers/<subscriber_id>/schedule-message
Content-Type: application/json

{
  "message": "আপনার message",
  "scheduled_time": "2025-11-06T15:30:00Z"
}
```

**উদাহরণ:**
```bash
curl -X POST http://localhost:5000/api/subscribers/1/schedule-message \
  -H "Content-Type: application/json" \
  -d '{
    "message": "This will be sent at 3:30 PM",
    "scheduled_time": "2025-11-06T15:30:00Z"
  }'
```

## 🔄 কিভাবে কাজ করে:

1. **Email-to-SMS Gateway**: 
   - Subscriber-এর phone number এবং carrier ব্যবহার করে email address তৈরি হয়
   - Example: `1234567890@myboostmobile.com`
   
2. **SMTP Server**: 
   - Email পাঠানো হয় SMTP server দিয়ে
   - `.env` file-এ SMTP configuration থাকতে হবে:
     ```
     SMTP_SERVER=smtp.gmail.com
     SMTP_PORT=587
     SMTP_USERNAME=your-email@gmail.com
     SMTP_PASSWORD=your-app-password
     SMTP_FROM_EMAIL=your-email@gmail.com
     ```

3. **Automatic Scheduler**: 
   - Scheduled messages প্রতি minute-এ check করে
   - সময় হয়ে গেলে automatically পাঠানো হয়

## ⚙️ SMTP Setup (Gmail Example):

1. **Gmail App Password তৈরি করুন:**
   - Google Account → Security → 2-Step Verification (enable করুন)
   - App passwords → Generate new password
   - এই password ব্যবহার করুন `SMTP_PASSWORD`-এ

2. **`.env` file-এ যোগ করুন:**
   ```
   SMTP_SERVER=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=your-email@gmail.com
   SMTP_PASSWORD=your-16-digit-app-password
   SMTP_FROM_EMAIL=your-email@gmail.com
   ```

## 📝 Testing:

**Test Script তৈরি করুন (`test_send_message.py`):**
```python
import requests
import json

BASE_URL = "http://localhost:5000"

# Get all subscribers
subscribers = requests.get(f"{BASE_URL}/api/subscribers").json()
print("Subscribers:", json.dumps(subscribers, indent=2))

# Send message to first subscriber
if subscribers['subscribers']:
    subscriber_id = subscribers['subscribers'][0]['id']
    response = requests.post(
        f"{BASE_URL}/api/subscribers/{subscriber_id}/send-sms",
        json={'message': 'Test message from API!'}
    )
    print("Response:", response.json())
```

## 🎯 Important Notes:

- ✅ Subscriber-এর `subscription_status` অবশ্যই `'active'` হতে হবে
- ✅ SMTP credentials সঠিক হতে হবে
- ✅ Carrier email gateway সঠিক হতে হবে
- ✅ Scheduled messages automatically প্রতি minute-এ process হয়

## 📞 Carrier Support:

Support করা carriers:
- Boost Mobile
- AT&T
- T-Mobile
- Verizon
- Sprint
- এবং আরো অনেক...

`email_sms_gateways.py` file-এ সব carrier list আছে।

