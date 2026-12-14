from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pathlib import Path

OUT = Path("ClipRush Project Handover and Administrator Guide.docx")
doc = Document()
section = doc.sections[0]
section.top_margin = Inches(.72); section.bottom_margin = Inches(.7)
section.left_margin = Inches(.78); section.right_margin = Inches(.78)
styles = doc.styles
styles['Normal'].font.name = 'Aptos'; styles['Normal']._element.rPr.rFonts.set(qn('w:ascii'), 'Aptos'); styles['Normal'].font.size = Pt(10.5)
styles['Normal'].paragraph_format.space_after = Pt(6)
for name, size in [('Title', 26), ('Heading 1', 17), ('Heading 2', 12)]:
    s = styles[name]; s.font.name = 'Aptos Display'; s._element.rPr.rFonts.set(qn('w:ascii'), 'Aptos Display'); s.font.size = Pt(size); s.font.color.rgb = RGBColor(0,0,0); s.font.bold = True
styles['Heading 1'].paragraph_format.space_before = Pt(16); styles['Heading 1'].paragraph_format.space_after = Pt(7)
styles['Heading 2'].paragraph_format.space_before = Pt(10); styles['Heading 2'].paragraph_format.space_after = Pt(4)

def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr(); shd = OxmlElement('w:shd'); shd.set(qn('w:fill'), fill); tcPr.append(shd)
def margins(cell):
    tcPr = cell._tc.get_or_add_tcPr(); tcMar = OxmlElement('w:tcMar')
    for side in ('top','start','bottom','end'):
        node = OxmlElement(f'w:{side}'); node.set(qn('w:w'), '105'); node.set(qn('w:type'), 'dxa'); tcMar.append(node)
    tcPr.append(tcMar)
def border_table(t):
    borders=OxmlElement('w:tblBorders')
    for edge in ('top','left','bottom','right','insideH','insideV'):
        x=OxmlElement(f'w:{edge}'); x.set(qn('w:val'),'single'); x.set(qn('w:sz'),'4'); x.set(qn('w:color'),'D9D9D9'); borders.append(x)
    t._tbl.tblPr.append(borders)
def table(headers, rows, widths):
    t=doc.add_table(rows=1, cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False; border_table(t)
    for i,h in enumerate(headers):
        c=t.rows[0].cells[i]; c.text=h; shade(c,'17365D'); margins(c); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER; c.width=Inches(widths[i])
        for r in c.paragraphs[0].runs: r.font.bold=True; r.font.color.rgb=RGBColor(255,255,255); r.font.size=Pt(9)
    for ridx,row in enumerate(rows):
        cells=t.add_row().cells
        for i,value in enumerate(row):
            c=cells[i]; c.text=value; margins(c); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER; c.width=Inches(widths[i])
            if ridx % 2: shade(c,'F3F6FA')
            for p in c.paragraphs:
                for r in p.runs: r.font.size=Pt(9)
    doc.add_paragraph().paragraph_format.space_after=Pt(2)
def bullet(text): doc.add_paragraph(text, style='List Bullet')
def numbered(text): doc.add_paragraph(text, style='List Number')
def para(text, lead=None):
    p=doc.add_paragraph()
    if lead: r=p.add_run(lead); r.bold=True
    p.add_run(text)
def pb(): doc.add_page_break()

p=doc.add_paragraph(style='Title'); p.add_run('ClipRush Project Handover and Administrator Guide')
p=doc.add_paragraph('Current delivery status, remaining implementation plan, and administrator responsibilities'); p.runs[0].font.size=Pt(13); p.runs[0].font.color.rgb=RGBColor(75,75,75)
doc.add_paragraph()
para('This guide tells the project owner exactly what is working today, what is still required before ClipRush becomes an end-to-end Shorts production studio, and which accounts, software, credentials, and operating practices the administrator must provide or manage.', 'Purpose. ')
para('Phase 1 is complete and usable. It is a local video intake and validation application. It does not yet create Shorts, transcribe speech, add subtitles, generate metadata, approve content, or upload to YouTube. Those capabilities are planned work, not present functionality.', 'Current conclusion. ')
table(['Area', 'Current status', 'Administrator action now'], [
['Application foundation', 'Complete', 'Run the application locally and keep the project folder backed up.'],
['Local video upload and validation', 'Complete after FFmpeg setup', 'Add FFmpeg and FFprobe to Windows PATH.'],
['AI clipping, subtitles, metadata', 'Not implemented', 'No key required now; plan local model storage before Phase 2.'],
['Approval workflow', 'Not implemented', 'Define who may approve videos before Phase 4.'],
['YouTube OAuth and publishing', 'Not implemented', 'Create Google Cloud credentials only when Phase 5 begins.'],
['Hosted database or SQL account', 'Not required', 'SQLite is local and included; no database account or API key is needed.'],
], [1.7,1.65,3.35])
doc.add_paragraph('Document date: 18 November 2026', style='Caption')

pb(); doc.add_heading('What Has Been Completed', level=1)
para('The delivered Phase 1 build is intentionally limited to the first agreed stage: a reliable local entry point for source video. It has no hidden cloud dependency and does not publish or share material.')
table(['Component', 'Delivered behavior', 'Where it lives'], [
['Dashboard', 'Responsive ClipRush dashboard with production metrics, activity history, media-engine state, and source library.', 'frontend/index.html and frontend/styles.css'],
['Upload control', 'Requires a rights confirmation before a local video can be uploaded. Accepts MP4, MOV, MKV, AVI, WebM, and M4V.', 'POST /api/videos'],
['File protection', 'Writes uploads atomically, limits size to 10 GB by default, and calculates SHA-256 to prevent duplicate imports.', 'backend/services.py'],
['Media validation', 'Runs FFprobe in a background task and records duration, resolution, FPS, codec, and video/audio-stream validation result.', 'backend/services.py'],
['Job recovery', 'Shows queued, validating, ready, and failed states. Failed validation can be retried; videos can be removed.', 'Dashboard and API'],
['Local storage', 'Uses SQLite for records and videos/originals for source media. No external SQL service is used.', 'data/cliprush.db and videos/originals'],
['Launch and checks', 'Includes run.bat, Windows instructions, and three automated unit tests.', 'run.bat, README.md, tests/test_api.py'],
], [1.42,3.3,2.0])
doc.add_heading('Current Limitations', level=2)
bullet('FFmpeg and FFprobe were not detected on the development shell PATH. The app correctly reports this and refuses to claim a file is validated. The administrator must fix PATH before processing real videos.')
bullet('The library stores originals only. No clips or vertical renders are produced yet.')
bullet('No authentication is included because this is a single-user local installation. Do not expose it to a network until access control is designed.')
bullet('The current browser smoke check could not be run in the restricted development sandbox; the Python backend compiles and the three unit checks pass.')
doc.add_heading('How to Run the Current Version', level=1)
for text in ['Install Python 3.13 or later if it is not already installed.','Install a trusted Windows FFmpeg build and ensure both ffmpeg.exe and ffprobe.exe are on the system PATH.','Open a new PowerShell window and confirm ffmpeg -version and ffprobe -version both work.','Double-click run.bat in the ClipRush folder. The first launch creates a virtual environment and installs Python packages.','Open http://127.0.0.1:8000, confirm processing rights, upload a video, and wait for its state to become Ready for clipping.']: numbered(text)

pb(); doc.add_heading('Work Still Required', level=1)
para('The remaining work is grouped in delivery order. Each stage should be completed, tested with real representative videos, and accepted before work begins on the next stage.')
table(['Phase', 'Required implementation', 'Definition of done'], [
['2 AI analysis and clipping', 'Add Faster Whisper transcription, speech and silence analysis, scene-change detection, engagement scoring, highlight boundaries, cancellation, and recovery.', 'A 15 to 60 second source clip is selected from meaningful moments rather than equal time slices.'],
['3 Rendering and metadata', 'Render 9:16 clips with FFmpeg, reframing or blur options, preserve source audio, generate editable SRT and ASS subtitles, and create factual local metadata suggestions.', 'A source produces playable vertical Shorts, synchronized subtitles, and three editable title options.'],
['4 Review and approvals', 'Create clip preview, title and description editing, timestamp adjustment, subtitle regeneration, approve reject delete actions, and audit history.', 'No video can enter the publishing queue unless a named user explicitly approves it.'],
['5 YouTube publishing', 'Implement Google OAuth, encrypted token storage, duplicate upload guard, visibility and schedule controls, status polling, and API error recovery.', 'Only approved clips can be uploaded, with user selected visibility or schedule.'],
['6 Analytics and expansion', 'Add reporting, outcome tracking, configurable categories, and possible model improvement based on published performance.', 'Administrator can review processing, approval, publishing, and performance data by category.'],
], [1.25,3.45,2.0])
doc.add_heading('Recommended Build Order Within the Next Phase', level=2)
for text in ['Add a durable job table and worker abstraction before adding heavyweight AI work. This prevents a restart from losing job state.','Build the transcription adapter with a small Faster Whisper model first, then expose model and CPU GPU settings in configuration.','Use transcript boundaries, silence intervals, audio intensity, and scene changes to form candidate clips. Store the reasons for each score so suggestions are explainable.','Render a simple vertical center crop before adding more complex face or object tracking and animated subtitle styles.','Add explicit acceptance tests using a short, rights cleared sample video before moving to approval and YouTube work.']: numbered(text)

pb(); doc.add_heading('Administrator Checklist', level=1)
para('This section separates what is needed immediately from what should wait until the relevant feature is built. Do not create or paste credentials into source files.')
doc.add_heading('Needed Immediately', level=2)
table(['Item', 'Why it is needed', 'Administrator task'], [
['FFmpeg and FFprobe', 'Required to validate media now and render video later.', 'Install a trusted build, add its bin folder to PATH, reopen PowerShell, and verify both version commands.'],
['Local disk space', 'Original footage and later generated clips are stored locally.', 'Reserve at least 100 GB initially; 250 GB or more is more comfortable for regular 1080p work. Use a fast SSD.'],
['Source-video rights', 'The app requires the operator to have permission to process every source.', 'Use only self-owned, licensed, or otherwise authorized material. Maintain any license or permission record outside the app.'],
['Backups', 'SQLite and original videos are local files.', 'Back up data/cliprush.db and videos to an encrypted external drive or private backup location at least weekly. Stop the app before copying SQLite.'],
['Windows account security', 'The database and later OAuth tokens are protected by local account access.', 'Use a password or PIN protected Windows account and BitLocker device encryption. Do not share the ClipRush folder casually.'],
], [1.55,2.55,2.6])
doc.add_heading('Not Needed for the Current Phase', level=2)
for text in ['No SQL server, cloud database, database username, or database API key. The app uses a local SQLite file.','No OpenAI key, paid AI API key, or subscription. Planned AI processing is local first.','No YouTube or Google credential yet. There is no publishing code in the current version.','No web hosting or public domain. The application is intended to run only on the administrator computer during this stage.']: bullet(text)
doc.add_heading('Plan Before Phase 2', level=2)
table(['Decision', 'Administrator choice'], [
['AI model quality and speed', 'Start with a small or base Faster Whisper model for this RTX 3050 4 GB laptop. Keep a medium model optional; it may be slower or need CPU fallback.'],
['Model storage', 'Allow 5 to 15 GB extra disk space for downloaded models and caches. Decide where offline models will be stored and backed up.'],
['Content category defaults', 'Confirm GTA 6 as the first default category and supply examples of desired safe, truthful title tone.'],
['Music policy', 'Decide whether background music is allowed. If yes, provide only properly licensed tracks and document their license.'],
['Approval authority', 'Identify the person allowed to approve publication. Phase 4 should record their identity and timestamp.'],
], [2.15,4.55])

pb(); doc.add_heading('Google and YouTube Setup for Phase 5', level=1)
para('Do not create these credentials prematurely if YouTube publishing is not being built next. When Phase 5 starts, the owner should create and control the Google Cloud project; the developer should never need the owner’s Google password.')
table(['Step', 'Administrator action', 'Security requirement'], [
['1 Create project', 'Create a dedicated Google Cloud project owned by the channel owner or organization.', 'Do not use a personal developer project that could be deleted or inaccessible later.'],
['2 Enable API', 'Enable YouTube Data API v3 in that project.', 'Review quota usage and Google policy requirements.'],
['3 Configure consent', 'Set up the OAuth consent screen, support email, test users while in testing, and any required public information before production.', 'Request only scopes needed to upload and manage the owner’s videos.'],
['4 Create OAuth client', 'Create an OAuth client for a desktop local application. The exact redirect URI and flow must match the Phase 5 implementation.', 'Do not place client secret or token files in frontend JavaScript, Git, screenshots, or chat.'],
['5 Connect channel', 'Use the Google OAuth browser flow to grant the app access to the intended YouTube channel.', 'The administrator signs in directly; no password is provided to ClipRush or its developer.'],
['6 Store credentials', 'Put IDs, secrets, and an encryption key in a local .env file or Windows credential store, excluded from shared backups.', 'Restrict file permissions to the Windows user running ClipRush.'],
], [1.2,3.45,2.05])
doc.add_heading('Future Environment Variables', level=2)
para('These names are proposed for the Phase 5 implementation. They are not required today and must remain blank until the integration exists.')
table(['Variable', 'Purpose'], [
['CLIPRUSH_GOOGLE_CLIENT_ID', 'Google OAuth client identifier.'],['CLIPRUSH_GOOGLE_CLIENT_SECRET', 'Google OAuth client secret for the local app flow.'],['CLIPRUSH_GOOGLE_REDIRECT_URI', 'Approved local OAuth callback URL.'],['CLIPRUSH_TOKEN_ENCRYPTION_KEY', 'A strong locally stored key used to encrypt refresh tokens at rest.'],
], [2.75,3.95])
para('OAuth client identifiers are not passwords, but client secrets and refresh tokens are sensitive. Rotate credentials immediately if they are accidentally committed, copied into a public issue, or shared with an unauthorized person.', 'Important. ')
doc.add_heading('Database Growth Decision', level=2)
para('SQLite is the right default for one administrator on one Windows laptop. Move to PostgreSQL only if multiple people need simultaneous access, the app becomes network hosted, or the workload materially exceeds a single machine workflow. That future migration would require a database host, user account, password or connection string, backups, patching, and network access controls.')

pb(); doc.add_heading('Operating and Security Rules', level=1)
table(['Rule', 'Operational expectation'], [
['Keep it local', 'Do not bind the current application to a public IP address or publish it through a router. It has no user authentication yet.'],
['Preserve approval control', 'Treat the approval state as a release gate. Future code must reject uploads unless an explicit approval record exists.'],
['Use lawful source material', 'Do not download, bypass DRM, circumvent access controls, or process third party material without authorization.'],
['Manage disk use', 'Review videos/originals and later videos/generated regularly. Delete material only after confirming a backup is usable.'],
['Monitor failures', 'Investigate failed validation and later processing failures instead of retrying indefinitely. Preserve logs when asking for support.'],
['Update deliberately', 'Back up database and project configuration before upgrading Python packages, FFmpeg, GPU drivers, models, or ClipRush code.'],
['Keep secrets out of code', 'Use .env or a credential manager; ensure .env, OAuth token stores, and generated media are excluded from version control.'],
], [2.05,4.65])
doc.add_heading('Administrator Acceptance Checklist', level=1)
for text in ['FFmpeg and FFprobe version commands work in a newly opened PowerShell window.','ClipRush starts with run.bat and opens at http://127.0.0.1:8000.','A small authorized test video uploads and reaches Ready for clipping.','The administrator can identify data/cliprush.db and videos/originals as the files to back up.','No Google password, API key, OAuth token, or secret has been put in source code or sent over chat.','The owner has selected the next development priority: Phase 2 AI analysis and clipping.']: bullet('☐ ' + text)
doc.add_heading('Support Information to Collect if Something Fails', level=2)
para('Provide the ClipRush version, Windows version, Python version, output of ffmpeg -version and ffprobe -version, the exact dashboard error message, and relevant non-secret log entries. Never include Google passwords, client secrets, refresh tokens, or full source videos in a support request unless a secure transfer method has been agreed.')
for sec in doc.sections:
    p=sec.footer.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.RIGHT; r=p.add_run('ClipRush administrator guide'); r.font.size=Pt(8); r.font.color.rgb=RGBColor(105,105,105)
doc.core_properties.title='ClipRush Project Handover and Administrator Guide'; doc.core_properties.subject='Project status and administrator setup requirements'; doc.core_properties.author='ClipRush Project Team'
doc.save(OUT); print(OUT.resolve())
