"""
RequestLoggingMiddleware
------------------------
Logs every HTTP request to the console:
  [METHOD] /path/  →  STATUS  (Xms)

Registered in settings.py MIDDLEWARE list (first entry so it times everything).
Django middleware contract:
  - __init__(self, get_response)  called once at startup
  - __call__(self, request)       called for every request
"""

import time

class RequestLoggingMiddleware:
   def __init__(self, get_response):
      # Django calls this once when the server starts.
      # get_response is the next middleware (or the view) in the chain.
      self.get_response = get_response

   def __call__(self, request):
      # ── Before the view
      start_time = time.time()

      # ── Call the view (and all downstream middleware)
      response = self.get_response(request)

      # ── After the view
      duration_ms = (time.time() - start_time) * 1000

      print(
        f"[{request.method}] {request.path}  "
        f"→  {response.status_code}  "
        f"({duration_ms:.2f}ms)"
      )

      return response
