import os
from typing import List, Dict, Any, Optional
from django.conf import settings
from allauth.socialaccount.models import SocialToken, SocialApp
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

class GoogleDriveClient:
    def __init__(self, user):
        self.user = user
        self.service = self._build_service()

    def _build_service(self):
        """
        Builds authenticated Google Drive v3 client from user's SocialToken.
        """
        token = SocialToken.objects.filter(account__user=self.user, account__provider='google').first()
        if not token:
            return None

        app = SocialApp.objects.filter(provider='google').first()
        client_id = app.client_id if app else settings.GOOGLE_CLIENT_ID
        client_secret = app.secret if app else settings.GOOGLE_CLIENT_SECRET

        credentials = Credentials(
            token=token.token,
            refresh_token=token.token_secret,
            token_uri='https://oauth2.googleapis.com/token',
            client_id=client_id,
            client_secret=client_secret,
            scopes=['https://www.googleapis.com/auth/drive.file']
        )

        return build('drive', 'v3', credentials=credentials, cache_discovery=False)

    def is_connected(self) -> bool:
        return self.service is not None

    def list_folders(self) -> List[Dict[str, str]]:
        """
        Lists available Google Drive folders for backup destination selection.
        """
        if not self.service:
            return []

        try:
            results = self.service.files().list(
                q="mimeType = 'application/vnd.google-apps.folder' and trashed = false",
                fields="files(id, name, createdTime)",
                pageSize=25,
                orderBy="modifiedTime desc"
            ).execute()

            return results.get('files', [])
        except Exception as e:
            print(f"Error listing drive folders: {e}")
            return []

    def create_folder(self, folder_name: str = "HealthConnect Studio Backups") -> Optional[str]:
        """
        Creates a dedicated folder in the user's Google Drive.
        """
        if not self.service:
            return None

        file_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder'
        }

        try:
            folder = self.service.files().create(body=file_metadata, fields='id').execute()
            return folder.get('id')
        except Exception as e:
            print(f"Error creating folder: {e}")
            return None

    def upload_file(self, file_path: str, folder_id: Optional[str] = None, mime_type: str = 'application/octet-stream') -> Dict[str, Any]:
        """
        Uploads a local backup file to Google Drive.
        """
        if not self.service:
            raise ValueError("Google Drive is not connected for this account.")

        file_name = os.path.basename(file_path)
        file_metadata = {'name': file_name}
        if folder_id:
            file_metadata['parents'] = [folder_id]

        media = MediaFileUpload(file_path, mimetype=mime_type, resumable=True)

        try:
            file_record = self.service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id, name, size, webViewLink, createdTime'
            ).execute()

            return file_record
        except Exception as e:
            raise RuntimeError(f"Google Drive upload failed: {str(e)}")
