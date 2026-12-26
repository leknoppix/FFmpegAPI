# Threat model: Audio Converter (CloudConvert v2-compatible)
108	<!-- threat-model-format: 1 -->
109	
110	## System
111	A FastAPI-based service providing audio conversion using FFmpeg. It offers an API compatible with CloudConvert v2. 
112	The system runs as a containerized service (Docker) and uses Redis/Celery for asynchronous processing and PostgreSQL for state management.
113	Test files, migration scripts, and `graphify-out/` are not shipped to production.
114	
115	## Principals
116	- P1 Anonymous User: Can reach public routes and docs (if enabled). Controls: No specific audio input unless registration is public.
117	- P2 Registered User: Authenticated user. Controls: Audio files, job parameters (metadata, output format), and job lifecycle.
118	- P3 Administrator: High-privilege user. Controls: System configuration, all users' data, and worker settings.
119	- P4 System Operator: Has access to the host, .env, and docker-compose. Controls: Infrastructure and secrets. (Assumed trusted).
120	
121	## Assets
122	- A1 User Audio Data: Original and converted files.
123	- A2 User Metadata: Job history, account details.
124	- A3 Service Availability: Ability to process conversions (CPU/Storage).
125	- A4 Secrets: Database credentials, APP_SECRET_KEY.
126	
127	## Wanted
128	- W1 Unauthorized access to other users' audio files or job details. Where: S1, S2. Why: Privacy and data isolation. (Assumed)
129	- W2 Remote Code Execution (RCE) via malicious audio files through FFmpeg. Where: S1. Why: Host compromise. (Assumed)
130	- W3 Denial of Service (DoS) via resource exhaustion (disk, CPU) using oversized or complex files. Where: S1. Why: Service availability. (Assumed)
131	- W4 Authentication/Authorization bypass to reach administrative or other users' endpoints. Where: S1, S2. Why: Data and control isolation. (Assumed)
132	
133	## Not wanted
134	- N1 Low-impact informational leaks in development mode (e.g., Swagger/Redoc enabled in dev). Reason: Accepted risk during development.
135	- N2 Weaknesses that require P4 (System Operator) access to exploit. Reason: Operator is assumed trusted.
136	
137	## Validation
138	- V1 A finding must name the API endpoint, the principal involved, and the specific field or file that triggers the defect.
139	- V2 For RCE/FFmpeg findings, show the malicious payload or FFmpeg command-line flags that enable the exploit.
140	- V3 For DoS, demonstrate that a single unauthenticated or low-privilege request can saturate system resources.
141	
142	## Surfaces
143	### S1 Audio API (v2)
144	- paths: `app/api/v2/audio/**`, `app/api/v2/jobs/**`, `app/api/v2/tasks/**`
145	- reached by: P1, P2
146	- input: Audio files, job JSON parameters, task IDs.
147	- invariants:
148	  - I1 Every request to these routes (except public info) calls `get_current_user_dep`. Enforced: `app/main.py` `get_auth_dependency`.
149	  - I2 Max upload size is enforced by configuration. Enforced: `app/core/config.py` `MAX_UPLOAD_SIZE_MB`.
150	- sinks: FFmpeg command execution, Local storage writes.
151	
152	### S2 Web UI
153	- paths: `app/web/routes.py`
154	- reached by: P1, P2
155	- input: Form data, session cookies.
156	- invariants:
157	  - I1 CSRF protection or secure session management. (Assumed)
158	- sinks: HTML rendering, session cookie issuance.
159	
160	## Global invariants
161	- G1 Security headers are applied to all responses. Enforced: `app/main.py` `SecurityHeadersMiddleware`.
162	- G2 Database queries are parameterized via SQLAlchemy. Enforced: `app/database/` usage of SQLAlchemy models.
163	