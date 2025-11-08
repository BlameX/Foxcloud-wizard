import subprocess
import uuid
import os
import sys
import re
import shutil
import platform
import tempfile
import urllib.request
import urllib.parse
import zipfile
import json
import secrets
import base64
import hashlib
import http.server
import socketserver
import threading
import webbrowser
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import requests


class OAuthCallbackHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass
    
    def do_GET(self):
        if self.path.startswith('/oauth/callback'):
            query = urlparse(self.path).query
            params = parse_qs(query)
            
            if 'code' in params and 'state' in params:
                self.server.auth_code = params['code'][0]
                self.server.auth_state = params['state'][0]
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(b'<html><head><title>Success</title></head><body><h1>Authentication successful!</h1><p>You can close this window and return to the application.</p></body></html>')
            else:
                self.server.auth_code = None
                self.send_response(400)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(b'<html><body><h1>Authentication failed!</h1></body></html>')
        else:
            self.send_response(404)
            self.end_headers()


class WorkerBot:
    def __init__(self):
        self.worker_name = f"foxcloud-{uuid.uuid4().hex[:8]}"
        self.worker_dir = Path(self.worker_name)
        self.worker_js_path = Path("worker.js")
        self.proxy_ip_path = Path("proxy_ip.txt")
        self.worker_url = None
        self.app_dir = Path(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))))
        self.access_token = None
        self.account_id = None
        
        self.oauth_config = {
            'client_id': '54d11594-84e4-41aa-b438-e81b8fa78ee7',
            'redirect_uri': 'http://localhost:8976/oauth/callback',
            'auth_url': 'https://dash.cloudflare.com/oauth2/auth',
            'token_url': 'https://dash.cloudflare.com/oauth2/token',
            'scopes': [
                'account:read', 'user:read', 'workers:write', 'workers_kv:write',
                'workers_routes:write', 'workers_scripts:write', 'workers_tail:read',
                'd1:write', 'pages:write', 'pages:read', 'zone:read', 'ssl_certs:write',
                'ai:write', 'queues:write', 'pipelines:write', 'secrets_store:write',
            ]
        }
        
    def generate_code_verifier(self):
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode('utf-8').rstrip('=')
    
    def generate_code_challenge(self, verifier):
        challenge = hashlib.sha256(verifier.encode('utf-8')).digest()
        return base64.urlsafe_b64encode(challenge).decode('utf-8').rstrip('=')
    
    def generate_state(self):
        return base64.urlsafe_b64encode(secrets.token_bytes(16)).decode('utf-8').rstrip('=')
    
    def generate_auth_url(self, state, code_challenge):
        scopes = ' '.join(self.oauth_config['scopes'])
        params = {
            'client_id': self.oauth_config['client_id'],
            'redirect_uri': self.oauth_config['redirect_uri'],
            'response_type': 'code',
            'scope': scopes,
            'state': state,
            'code_challenge': code_challenge,
            'code_challenge_method': 'S256',
            'access_type': 'offline'
        }
        query = '&'.join([f'{k}={urllib.parse.quote(v)}' for k, v in params.items()])
        return f"{self.oauth_config['auth_url']}?{query}"
    
    def exchange_code_for_token(self, code, code_verifier):
        data = {
            'grant_type': 'authorization_code',
            'client_id': self.oauth_config['client_id'],
            'code': code,
            'redirect_uri': self.oauth_config['redirect_uri'],
            'code_verifier': code_verifier
        }
        response = requests.post(self.oauth_config['token_url'], data=data)
        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(f"Token exchange failed: {response.text}")
    
    def oauth_login(self):
        print("Starting OAuth login...")
        
        state = self.generate_state()
        code_verifier = self.generate_code_verifier()
        code_challenge = self.generate_code_challenge(code_verifier)
        
        auth_url = self.generate_auth_url(state, code_challenge)
        
        try:
            server = socketserver.TCPServer(("localhost", 8976), OAuthCallbackHandler, bind_and_activate=False)
            server.allow_reuse_address = True
            server.server_bind()
            server.server_activate()
        except OSError:
            print("Port 8976 is already in use. Please close any applications using this port.")
            return False
        
        server.auth_code = None
        server.auth_state = None
        
        def run_server():
            server.timeout = 1
            start_time = time.time()
            timeout = 180
            while (time.time() - start_time) < timeout:
                server.handle_request()
                if server.auth_code is not None:
                    break
                time.sleep(0.1)
            try:
                server.server_close()
            except:
                pass
        
        server_thread = threading.Thread(target=run_server, daemon=True)
        server_thread.start()
        
        time.sleep(0.5)
        
        print("Opening browser for Cloudflare login...")
        print("Please complete the login in your browser.")
        try:
            webbrowser.open(auth_url)
        except:
            print(f"Please open this URL in your browser: {auth_url}")
        
        server_thread.join(timeout=180)
        
        if server.auth_code is None:
            print("Authentication timeout!")
            return False
        
        if server.auth_state != state:
            print("Invalid state parameter!")
            return False
        
        print("Exchanging code for token...")
        try:
            token_data = self.exchange_code_for_token(server.auth_code, code_verifier)
            self.access_token = token_data.get('access_token')
            if not self.access_token:
                print("No access token received!")
                return False
            print("Authentication successful!")
            return True
        except Exception as e:
            print(f"Token exchange failed: {e}")
            return False
    
    def get_account_id(self):
        if self.account_id:
            return self.account_id
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        try:
            response = requests.get('https://api.cloudflare.com/client/v4/accounts', headers=headers, timeout=30)
            if response.status_code == 200:
                data = response.json()
                if data.get('success') and data.get('result') and len(data['result']) > 0:
                    self.account_id = data['result'][0]['id']
                    return self.account_id
        except Exception as e:
            print(f"Error getting account ID: {e}")
        return None
    
    def download_file(self, url, dest):
        try:
            print(f"Downloading {os.path.basename(str(dest))}...")
            urllib.request.urlretrieve(url, dest)
            return True
        except Exception as e:
            print(f"Download failed: {e}")
            return False
    
    def get_proxy_ips(self):
        if not self.proxy_ip_path.exists():
            self.download_file("https://raw.githubusercontent.com/code3-dev/code3-dev/main/proxy_ip", self.proxy_ip_path)
        if not self.proxy_ip_path.exists():
            return ""
        with open(self.proxy_ip_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        ip_list = [f"{line.strip()}:443" if ':' not in line.strip() else line.strip() for line in lines if line.strip() and not line.strip().startswith('#')]
        return ','.join(ip_list)
    
    def create_worker(self):
        if self.worker_dir.exists():
            shutil.rmtree(self.worker_dir)
        self.worker_dir.mkdir()
        if not self.worker_js_path.exists():
            self.download_file("https://github.com/code3-dev/foxcloud/releases/download/v1.0.0/worker.js", self.worker_js_path)
        (self.worker_dir / "wrangler.toml").write_text(f'name = "{self.worker_name}"\nmain = "worker.js"\ncompatibility_date = "2024-01-01"\n')
        shutil.copy(self.worker_js_path, self.worker_dir / "worker.js")
    
    def upload_worker(self):
        if not self.account_id:
            if not self.get_account_id():
                return False
        
        headers = {
            'Authorization': f'Bearer {self.access_token}'
        }
        
        url = f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/workers/scripts/{self.worker_name}'
        
        with open(self.worker_js_path, 'r', encoding='utf-8') as f:
            worker_script = f.read()
        
        worker_metadata = {
            "main_module": "worker.js"
        }
        
        files = {
            "worker.js": ("worker.js", worker_script, "application/javascript+module"),
            "metadata": ("metadata.json", json.dumps(worker_metadata), "application/json")
        }
        
        try:
            response = requests.put(url, headers=headers, files=files, timeout=60)
            if response.status_code in [200, 201]:
                result = response.json()
                if result.get('success'):
                    print("Worker uploaded successfully!")
                    return True
                else:
                    error_text = json.dumps(result.get('errors', result), indent=2)
                    print(f"Upload failed: {error_text[:500]}")
                    return False
            else:
                error_text = response.text
                print(f"Upload failed: {response.status_code}")
                print(f"Error details: {error_text[:500]}")
                return False
        except Exception as e:
            print(f"Upload error: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_user_info(self):
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        try:
            response = requests.get(
                'https://api.cloudflare.com/client/v4/user',
                headers=headers,
                timeout=30
            )
            if response.status_code == 200:
                result = response.json()
                if result.get('success') and result.get('result'):
                    return result['result']
        except:
            pass
        return None
    
    def get_account_subdomain(self):
        user_info = self.get_user_info()
        if user_info:
            email = user_info.get('email', '')
            if email:
                email_prefix = email.split('@')[0]
                return email_prefix
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        try:
            response = requests.get(
                f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}',
                headers=headers,
                timeout=30
            )
            if response.status_code == 200:
                result = response.json()
                if result.get('success') and result.get('result'):
                    account = result['result']
                    settings = account.get('settings', {})
                    return settings.get('workers_subdomain') or account.get('subdomain')
        except:
            pass
        return None
    
    def get_worker_url(self):
        if not self.account_id:
            if not self.get_account_id():
                return None
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        try:
            get_subdomain_response = requests.get(
                f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/workers/scripts/{self.worker_name}/subdomain',
                headers=headers,
                timeout=30
            )
            
            if get_subdomain_response.status_code == 200:
                result = get_subdomain_response.json()
                if result.get('success') and result.get('result'):
                    subdomain_data = result['result']
                    subdomain = subdomain_data.get('subdomain')
                    
                    if subdomain:
                        subdomain = subdomain.strip()
                        if subdomain and ('.' in subdomain or 'workers.dev' in subdomain):
                            if not subdomain.startswith('http'):
                                if not subdomain.endswith('.workers.dev'):
                                    if '.' in subdomain:
                                        subdomain = f"{subdomain}.workers.dev"
                                    else:
                                        account_subdomain = self.get_account_subdomain()
                                        if account_subdomain:
                                            subdomain = f"{self.worker_name}.{account_subdomain}.workers.dev"
                                        else:
                                            subdomain = f"{subdomain}.workers.dev"
                                return f"https://{subdomain}"
                            return subdomain
            
            try:
                workers_response = requests.get(
                    f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/workers/scripts/{self.worker_name}',
                    headers=headers,
                    timeout=30
                )
                if workers_response.status_code == 200:
                    workers_result = workers_response.json()
                    if workers_result.get('success') and workers_result.get('result'):
                        worker_info = workers_result['result']
                        routes = worker_info.get('routes', [])
                        if routes:
                            for route in routes:
                                pattern = route.get('pattern', '')
                                if '.workers.dev' in pattern:
                                    url_match = re.search(r'https://([\w-]+\.[\w-]+\.workers\.dev)', pattern)
                                    if url_match:
                                        return f"https://{url_match.group(1)}"
            except:
                pass
            
            return None
        except Exception as e:
            return None
    
    def deploy_worker(self):
        if not self.account_id:
            if not self.get_account_id():
                return False
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        try:
            subdomain_payload = {"enabled": True}
            subdomain_response = requests.post(
                f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/workers/scripts/{self.worker_name}/subdomain',
                headers=headers,
                json=subdomain_payload,
                timeout=30
            )
            
            time.sleep(3)
            
            worker_url = self.get_worker_url()
            if worker_url:
                self.worker_url = worker_url
            else:
                if subdomain_response.status_code in [200, 201]:
                    result = subdomain_response.json()
                    if result.get('success') and result.get('result'):
                        subdomain_data = result['result']
                        subdomain = subdomain_data.get('subdomain') or subdomain_data.get('worker_subdomain')
                        if subdomain and subdomain.strip():
                            if not subdomain.startswith('http'):
                                if not subdomain.endswith('.workers.dev'):
                                    subdomain = f"{subdomain}.workers.dev"
                                self.worker_url = f"https://{subdomain}"
                            else:
                                self.worker_url = subdomain
                        else:
                            account_subdomain = self.get_account_subdomain()
                            if account_subdomain:
                                self.worker_url = f"https://{self.worker_name}.{account_subdomain}.workers.dev"
                            else:
                                self.worker_url = f"https://{self.worker_name}.workers.dev"
                    else:
                        account_subdomain = self.get_account_subdomain()
                        if account_subdomain:
                            self.worker_url = f"https://{self.worker_name}.{account_subdomain}.workers.dev"
                        else:
                            self.worker_url = f"https://{self.worker_name}.workers.dev"
                else:
                    account_subdomain = self.get_account_subdomain()
                    if account_subdomain:
                        self.worker_url = f"https://{self.worker_name}.{account_subdomain}.workers.dev"
                    else:
                        self.worker_url = f"https://{self.worker_name}.workers.dev"
            
            worker_url = self.get_worker_url()
            if worker_url:
                self.worker_url = worker_url
            
            print(f"Worker deployed: {self.worker_url}")
            return True
        except Exception as e:
            print(f"Deploy error: {e}")
            worker_url = self.get_worker_url()
            if worker_url:
                self.worker_url = worker_url
            return True
    
    def set_secret(self, key, value):
        if not self.account_id:
            if not self.get_account_id():
                return False
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        url = f'https://api.cloudflare.com/client/v4/accounts/{self.account_id}/workers/scripts/{self.worker_name}/secrets'
        
        secret_payload = {
            "name": key,
            "text": value,
            "type": "secret_text"
        }
        
        try:
            response = requests.put(url, headers=headers, json=secret_payload, timeout=30)
            if response.status_code in [200, 201]:
                result = response.json()
                if result.get('success'):
                    return True
                else:
                    print(f"  Warning: Failed to set {key}: {json.dumps(result.get('errors', result))[:200]}")
                    return False
            else:
                error_text = response.text[:200]
                print(f"  Warning: Failed to set {key}: {response.status_code} - {error_text}")
                return False
        except Exception as e:
            print(f"  Warning: Error setting {key}: {e}")
            return False
    
    def run(self):
        print("=" * 60)
        print("Cloudflare Worker Bot")
        print("=" * 60)
        
        print("\nStep 1: Authenticating with Cloudflare OAuth...")
        if not self.oauth_login():
            input("\nPress Enter to exit...")
            return
        
        print("\nStep 2: Getting account information...")
        if not self.get_account_id():
            print("Failed to get account ID!")
            input("\nPress Enter to exit...")
            return
        print(f"Account ID: {self.account_id}")
        
        account_subdomain = self.get_account_subdomain()
        if account_subdomain:
            print(f"Account subdomain: {account_subdomain}")
        
        print("\nStep 3: Getting proxy IPs...")
        proxy_ips = self.get_proxy_ips()
        if not proxy_ips:
            print("No proxy IPs found!")
            input("Press Enter to exit...")
            return
        print(f"Found {len(proxy_ips.split(','))} proxy IPs")
        
        print("\nStep 4: Creating worker project...")
        self.create_worker()
        print("Worker project created!")
        
        print("\nStep 5: Uploading worker...")
        if not self.upload_worker():
            input("Press Enter to exit...")
            return
        
        print("\nStep 6: Deploying worker...")
        self.deploy_worker()
        
        print("\nStep 7: Setting secrets...")
        worker_uuid = str(uuid.uuid4())
        print("Setting UUID...")
        self.set_secret("UUID", worker_uuid)
        print("Setting PROXY_IP...")
        self.set_secret("PROXY_IP", proxy_ips)
        
        print("\nStep 8: Final deployment...")
        self.deploy_worker()
        
        time.sleep(2)
        
        final_url = self.get_worker_url()
        if final_url and final_url != self.worker_url:
            self.worker_url = final_url
        
        if not self.worker_url or self.worker_url == f"https://{self.worker_name}.workers.dev":
            final_url = self.get_worker_url()
            if final_url:
                self.worker_url = final_url
        
        print("\n" + "=" * 60)
        print("Deployment Complete!")
        print("=" * 60)
        print(f"Subscription URL: {self.worker_url}/sub")
        print("=" * 60)
        input("\nPress Enter to exit...")


if __name__ == "__main__":
    bot = WorkerBot()
    bot.run()