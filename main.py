import os
import base64
import io
import re
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
import requests
from PyPDF2 import PdfReader
from docx import Document

# If modifying these SCOPES, delete the file token.json.
SCOPES = [
    'https://www.googleapis.com/auth/gmail.modify',
    'https://www.googleapis.com/auth/drive.file'
]

# Configure Ollama
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "deepseek-r1:14b"

def get_google_creds():
    """Service authentication for Gmail and Drive."""
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists('credentials.json'):
                print("Error: 'credentials.json' not found. Please follow the instructions to obtain it from Google Cloud Console.")
                return None
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return creds

def get_drive_folder_id(service, folder_name="Submissions"):
    """Finds or creates a folder in Google Drive."""
    query = f"name = '{folder_name}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    results = service.files().list(q=query, spaces='drive', fields='files(id, name)').execute()
    items = results.get('files', [])

    if items:
        return items[0]['id']
    
    file_metadata = {
        'name': folder_name,
        'mimeType': 'application/vnd.google-apps.folder'
    }
    folder = service.files().create(body=file_metadata, fields='id').execute()
    return folder.get('id')

def extract_text(file_content, filename):
    """Extracts text from PDF or DOCX content."""
    text = ""
    try:
        file_io = io.BytesIO(file_content)
        if filename.lower().endswith('.pdf'):
            reader = PdfReader(file_io)
            for page in reader.pages:
                text += page.extract_text() or ""
        elif filename.lower().endswith('.docx'):
            doc = Document(file_io)
            for para in doc.paragraphs:
                text += para.text + "\n"
    except Exception as e:
        print(f"Extraction error for {filename}: {e}")
    return text

def is_homework(text, filename):
    """Uses Ollama (DeepSeek) to check if the text content looks like homework."""
    if not text or not text.strip():
        return False
    
    prompt = f"""You are an assistant that identifies if a document is a student homework submission (e.g., an essay, math problems, a story summary, or a creative writing piece). 

The text might appear with extra newlines between words—ignore the formatting and focus on the meaning.

Respond with only 'YES' if it looks like a student's work/assignment, and 'NO' otherwise. 

Does this content look like a student's submission?

Content:
{text[:2000]}"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False
            },
            timeout=120
        )
        response.raise_for_status()
        full_response = response.json().get('response', '')
        
        answer = re.sub(r'<think>.*?</think>', '', full_response, flags=re.DOTALL | re.IGNORECASE).strip()
        
        return "YES" in answer.upper()
    except Exception as e:
        print(f"Ollama evaluation failed: {e}")
        return False

def upload_to_drive(service, folder_id, filename, content, mime_type):
    """Uploads a file to Google Drive."""
    file_metadata = {'name': filename, 'parents': [folder_id]}
    media = MediaIoBaseUpload(io.BytesIO(content), mimetype=mime_type)
    service.files().create(body=file_metadata, media_body=media, fields='id').execute()

def send_reply(service, thread_id, to_email, subject):
    """Sends a confirmation reply."""
    if not subject.startswith("Re: "):
        subject = "Re: " + subject
    
    message_text = "Hello,\n\nI have received your homework submission and saved it to Google Drive. Thank you!\n\nBest regards,\nYour Teacher"
    
    raw_message = base64.urlsafe_b64encode(
        f"To: {to_email}\nSubject: {subject}\nIn-Reply-To: {thread_id}\nReferences: {thread_id}\n\n{message_text}".encode('utf-8')
    ).decode('utf-8')
    
    service.users().messages().send(userId='me', body={'raw': raw_message, 'threadId': thread_id}).execute()

def find_attachments(parts):
    """Recursively find attachments in email parts."""
    attachments = []
    for part in parts:
        filename = part.get('filename', '')
        if part.get('parts'):
            attachments.extend(find_attachments(part.get('parts')))
        if filename and (filename.lower().endswith('.pdf') or filename.lower().endswith('.docx')):
            attachments.append(part)
    return attachments

def process_emails():
    creds = get_google_creds()
    if not creds:
        return

    try:
        gmail_service = build('gmail', 'v1', credentials=creds)
        drive_service = build('drive', 'v3', credentials=creds)

        query = 'subject:"Homework Submission" is:unread'
        results = gmail_service.users().messages().list(userId='me', q=query).execute()
        messages = results.get('messages', [])

        if not messages:
            print("No new unread 'Homework Submission' emails found.")
            return

        print(f"Found {len(messages)} unread messages. Processing...")
        folder_id = get_drive_folder_id(drive_service)

        for msg in messages:
            msg_id = msg['id']
            message = gmail_service.users().messages().get(userId='me', id=msg_id).execute()
            payload = message.get('payload', {})
            headers = payload.get('headers', [])
            
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), "No Subject")
            sender = next((h['value'] for h in headers if h['name'] == 'From'), "Unknown Sender")
            
            attachments = find_attachments([payload])
            if not attachments:
                continue

            for part in attachments:
                filename = part.get('filename')
                print(f"Processing submission from {sender}: {filename}...")
                
                attachment_id = part.get('body', {}).get('attachmentId')
                attachment = gmail_service.users().messages().attachments().get(
                    userId='me', messageId=msg_id, id=attachment_id).execute()
                
                data = base64.urlsafe_b64decode(attachment.get('data').encode('UTF-8'))
                text = extract_text(data, filename)
                
                if is_homework(text, filename):
                    upload_to_drive(drive_service, folder_id, filename, data, part.get('mimeType'))
                    send_reply(gmail_service, message['threadId'], sender, subject)
                    
                    gmail_service.users().messages().batchModify(
                        userId='me',
                        body={'ids': [msg_id], 'removeLabelIds': ['UNREAD']}
                    ).execute()
                    print(f"SUCCESS: Saved {filename} and sent response.")
                else:
                    print(f"SKIPPED: {filename} did not pass AI filter.")

    except HttpError as error:
        print(f"An error occurred: {error}")

if __name__ == '__main__':
    process_emails()
