from http.server import HTTPServer, BaseHTTPRequestHandler
import base64
import urllib.parse

class SubHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Парсим URL
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        
        if 'c' in params:
            try:
                # Декодируем base64 конфиг
                config = base64.b64decode(params['c'][0]).decode('utf-8')
                
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(config.encode('utf-8'))
            except Exception as e:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(str(e).encode())
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'Missing config')
    
    def log_message(self, format, *args):
        pass  # Тихий режим

if __name__ == '__main__':
    server = HTTPServer(('127.0.0.1', 8765), SubHandler)
    print('Sub server running on port 8765')
    server.serve_forever()
