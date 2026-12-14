// ClipRush Studio Frontend
let currentClipId = null;
let activeTab = 'dashboard';

const $ = s => document.querySelector(s);
const $$ = s => document.querySelectorAll(s);
const escapeHtml = s => {
  const d = document.createElement('div');
  d.textContent = s || '';
  return d.innerHTML;
};
const formatDuration = s => {
  if (s == null) return '—';
  const m = Math.floor(s / 60);
  const sec = String(Math.round(s % 60)).padStart(2, '0');
  return `${m}:${sec}`;
};
const formatTimeAgo = isoStr => {
  if (!isoStr) return '';
  const diff = (new Date() - new Date(isoStr)) / 1000;
  if (diff < 60) return 'Just now';
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
};

function toggleNavDropdown(id) {
  const el = $(`#${id}`);
  if (el) el.classList.toggle('open');
}

// Tab Switching
function switchTab(tabId) {
  activeTab = tabId;
  $$('.tab-content').forEach(el => el.classList.remove('active'));
  $$('aside nav a').forEach(el => el.classList.remove('active'));

  const targetTab = $(`#tab-${tabId}`);
  const targetNav = $(`nav a[data-tab="${tabId}"]`);
  if (targetTab) targetTab.classList.add('active');
  if (targetNav) targetNav.classList.add('active');

  // Auto-expand parent dropdown if inside one
  if (tabId === 'publish' || tabId === 'scheduler') {
    $('#navDropdownYt')?.classList.add('open');
  } else if (tabId === 'ig-publish' || tabId === 'instagram') {
    $('#navDropdownIg')?.classList.add('open');
  }

  if (tabId === 'dashboard') refreshDashboard();
  else if (tabId === 'videos') loadVideos();
  else if (tabId === 'series') loadSeriesView();
  else if (tabId === 'queue') loadJobs();
  else if (tabId === 'shorts') loadClips();
  else if (tabId === 'approval') loadApprovalQueue();
  else if (tabId === 'publish') loadPublishClips();
  else if (tabId === 'scheduler') loadSchedulerView();
  else if (tabId === 'ig-publish') loadInstagramPublishClips();
  else if (tabId === 'instagram') loadInstagramView();
  else if (tabId === 'settings') loadSettings();
}

// Bind Navigation
$$('aside nav a').forEach(a => {
  a.onclick = () => {
    const tab = a.getAttribute('data-tab');
    if (tab) switchTab(tab);
  };
});

// Setup Drag & Drop
const dropArea = $('#dropArea');
if (dropArea) {
  ['dragenter', 'dragover'].forEach(name => {
    dropArea.addEventListener(name, e => { e.preventDefault(); dropArea.classList.add('dragover'); }, false);
  });
  ['dragleave', 'drop'].forEach(name => {
    dropArea.addEventListener(name, e => { e.preventDefault(); dropArea.classList.remove('dragover'); }, false);
  });
  dropArea.addEventListener('drop', e => {
    const dt = e.dataTransfer;
    if (dt && dt.files.length) handleFileUpload(dt.files[0]);
  }, false);
}

// File Upload Handler
async function handleFileUpload(file) {
  if (!file) return;
  const rightsCheckbox = $('#quickRights');
  if (!rightsCheckbox.checked) {
    alert('Please confirm you hold the necessary rights to process this video.');
    return;
  }

  const statusEl = $('#quickUploadStatus');
  statusEl.textContent = `Uploading ${file.name}…`;
  statusEl.style.color = '#818cf8';

  const formData = new FormData();
  formData.append('file', file);
  formData.append('category', $('#cfgCategory')?.value || 'GTA 6');

  try {
    const res = await fetch('/api/videos', { method: 'POST', body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Upload failed');

    statusEl.textContent = `✓ Uploaded ${file.name}! Validation in progress.`;
    statusEl.style.color = '#34d399';
    rightsCheckbox.checked = false;
    setTimeout(() => {
      refreshDashboard();
      switchTab('videos');
    }, 1200);
  } catch (err) {
    statusEl.textContent = `Upload failed: ${err.message}`;
    statusEl.style.color = '#ef4444';
  }
}

// Intake Mode & URL Handlers
function switchIntakeMode(mode) {
  const fileBtn = $('#intakeModeFile');
  const urlBtn = $('#intakeModeUrl');
  const fileBox = $('#intakeFileBox');
  const urlBox = $('#intakeUrlBox');
  if (mode === 'url') {
    if (fileBtn) fileBtn.className = 'secondary';
    if (urlBtn) urlBtn.className = 'primary';
    if (fileBox) fileBox.style.display = 'none';
    if (urlBox) urlBox.style.display = 'block';
  } else {
    if (fileBtn) fileBtn.className = 'primary';
    if (urlBtn) urlBtn.className = 'secondary';
    if (fileBox) fileBox.style.display = 'block';
    if (urlBox) urlBox.style.display = 'none';
  }
}

function toggleLibraryUrlBox() {
  const panel = $('#libraryUrlPanel');
  if (!panel) return;
  panel.style.display = panel.style.display === 'none' ? 'block' : 'none';
  if (panel.style.display === 'block') {
    $('#libraryUrlInput')?.focus();
  }
}

async function handleQuickUrlSubmit() {
  const urlInput = $('#quickUrlInput');
  const categorySel = $('#quickUrlCategory');
  const rightsCheckbox = $('#quickRights');
  const statusEl = $('#quickUploadStatus');

  const url = (urlInput?.value || '').trim();
  if (!url) {
    alert('Please enter a video URL (e.g. YouTube, Twitch, or Kick).');
    return;
  }
  if (!rightsCheckbox || !rightsCheckbox.checked) {
    alert('Please confirm you hold the necessary rights to process this video.');
    return;
  }

  statusEl.textContent = 'Connecting to stream provider (yt-dlp) and queuing download…';
  statusEl.style.color = '#38bdf8';

  try {
    const res = await fetch('/api/videos/import-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, category: categorySel?.value || 'GTA 6' })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to import stream URL');

    statusEl.textContent = `✓ Ingestion queued: ${data.original_name}. Tracking live download in Queue!`;
    statusEl.style.color = '#34d399';
    urlInput.value = '';
    rightsCheckbox.checked = false;
    refreshDashboard();
    loadVideos();
    setTimeout(() => {
      switchTab('queue');
    }, 1200);
  } catch (err) {
    statusEl.textContent = `Import failed: ${err.message}`;
    statusEl.style.color = '#ef4444';
  }
}

async function handleLibraryUrlSubmit() {
  const urlInput = $('#libraryUrlInput');
  const categorySel = $('#libraryUrlCategory');
  const statusEl = $('#libraryUrlStatus');
  const btn = $('#libraryUrlBtn');

  const url = (urlInput?.value || '').trim();
  if (!url) {
    alert('Please enter a video URL (e.g. YouTube, Twitch, or Kick).');
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Queuing…';
  }
  if (statusEl) {
    statusEl.textContent = 'Connecting to stream provider (yt-dlp)…';
    statusEl.style.color = '#38bdf8';
  }

  try {
    const res = await fetch('/api/videos/import-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, category: categorySel?.value || 'GTA 6' })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to import stream URL');

    if (statusEl) {
      statusEl.textContent = `✓ Stream queued for download: ${data.original_name}!`;
      statusEl.style.color = '#34d399';
    }
    urlInput.value = '';
    if (btn) {
      btn.disabled = false;
      btn.textContent = '📥 Ingest Stream';
    }
    loadVideos();
    refreshDashboard();
    setTimeout(() => {
      switchTab('queue');
    }, 1200);
  } catch (err) {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '📥 Ingest Stream';
    }
    if (statusEl) {
      statusEl.textContent = `Import failed: ${err.message}`;
      statusEl.style.color = '#ef4444';
    }
  }
}

// Health & Engine Status
async function checkEngineHealth() {
  try {
    const res = await fetch('/api/health');
    const data = await res.json();
    const dot = $('#engineDot');
    const label = $('#engineLabel');
    if (data.ffmpeg_available && data.ffprobe_available) {
      dot.className = 'engine-dot';
      const cudaTxt = data.cuda_available ? ' · RTX GPU (CUDA)' : ' · CPU';
      label.textContent = `FFmpeg Ready${cudaTxt}`;
    } else {
      dot.className = 'engine-dot warn';
      label.textContent = 'FFmpeg Needs Setup';
    }
  } catch (e) {
    $('#engineLabel').textContent = 'Engine Offline';
  }
}

// Dashboard Refresh
async function refreshDashboard() {
  try {
    const res = await fetch('/api/dashboard');
    const data = await res.json();

    $('#statVideos').textContent = data.total_videos;
    $('#statShorts').textContent = data.total_shorts;
    $('#statPending').textContent = data.pending_approvals;
    $('#statApproved').textContent = data.approved_shorts;

    $('#navVideoCount').textContent = data.total_videos;
    $('#navShortsCount').textContent = data.total_shorts;
    $('#navApprovalCount').textContent = data.pending_approvals;

    if (data.active_jobs > 0) {
      $('#navQueueCount').style.display = 'inline-block';
      $('#navQueueCount').textContent = data.active_jobs;
    } else {
      $('#navQueueCount').style.display = 'none';
    }

    // Activity Feed
    const actList = $('#activityList');
    if (data.recent_activity && data.recent_activity.length) {
      actList.innerHTML = data.recent_activity.map(act => `
        <div class="event ${act.level}">
          <span>${escapeHtml(act.message)}</span>
          <time>${formatTimeAgo(act.created_at)}</time>
        </div>
      `).join('');
    } else {
      actList.innerHTML = '<p class="muted">No studio events recorded yet.</p>';
    }
    updateWaitingShortsBadge();
  } catch (e) {
    console.error('Error refreshing dashboard:', e);
  }
}

// Videos Library
async function loadVideos() {
  const tbody = $('#videoTableBody');
  try {
    const res = await fetch('/api/videos');
    const videos = await res.json();

    if (!videos.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No source videos added yet.</td></tr>';
      return;
    }

    tbody.innerHTML = videos.map(v => {
      const isReady = v.status === 'ready';
      return `
        <tr>
          <td>
            <strong>${escapeHtml(v.original_name)}</strong><br>
            <small class="muted">
              ${v.source_url ? `<a href="${escapeHtml(v.source_url)}" target="_blank" rel="noopener" style="color:#818cf8; text-decoration:none; margin-right:6px">🔗 Stream Link</a> · ` : ''}
              ${v.size_bytes ? `${(v.size_bytes / 1024 / 1024).toFixed(1)} MB` : 'Downloading stream…'}
            </small>
          </td>
          <td><span class="badge queued">${escapeHtml(v.category)}</span></td>
          <td>${v.width ? `${v.width}×${v.height} · ${v.fps} fps` : (v.status === 'downloading' ? 'Fetching stream…' : 'Inspecting…')}</td>
          <td>${v.duration_seconds ? formatDuration(v.duration_seconds) : '—'}</td>
          <td>
            <span class="badge ${v.status}">${v.status === 'ready' ? 'Ready for clipping' : (v.status === 'downloading' ? `Downloading (${v.progress}%)` : v.status)}</span>
            ${v.error_message ? `<br><small style="color:#ef4444">${escapeHtml(v.error_message)}</small>` : ''}
          </td>
          <td>
            ${isReady ? `<button class="primary" style="padding:5px 12px; font-size:0.8rem" onclick="analyzeVideo(${v.id})">✨ Generate Shorts</button>` : ''}
            ${v.status === 'failed' ? `<button class="secondary" style="padding:5px 10px; font-size:0.8rem" onclick="retryVideo(${v.id})">Retry</button>` : ''}
            <button class="link danger" onclick="deleteVideo(${v.id})">Remove</button>
          </td>
        </tr>
      `;
    }).join('');
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:#ef4444">Error loading videos: ${e.message}</td></tr>`;
  }
}

async function analyzeVideo(id) {
  try {
    const res = await fetch(`/api/videos/${id}/analyze`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to start AI clipping');
    alert('AI Speech Transcription & Highlight Clipping job launched! Switching to Queue tab to track progress.');
    switchTab('queue');
  } catch (e) {
    alert(`Could not start clipping: ${e.message}`);
  }
}

async function retryVideo(id) {
  await fetch(`/api/videos/${id}/retry`, { method: 'POST' });
  loadVideos();
}

async function deleteVideo(id) {
  if (confirm('Delete this source video and all its generated shorts?')) {
    await fetch(`/api/videos/${id}`, { method: 'DELETE' });
    loadVideos();
    refreshDashboard();
  }
}

// Processing Queue Selection & Controls
let selectedJobIds = new Set();
let isQueueCurrentlyPaused = false;

function toggleJobSelect(jobId, isChecked) {
  if (isChecked) {
    selectedJobIds.add(jobId);
  } else {
    selectedJobIds.delete(jobId);
  }
  updateQueueSelectionUI();
}

function toggleSelectAllQueue(isChecked) {
  const cbs = document.querySelectorAll('.queue-job-cb');
  cbs.forEach(cb => {
    const id = parseInt(cb.dataset.id, 10);
    cb.checked = isChecked;
    if (isChecked) {
      selectedJobIds.add(id);
    } else {
      selectedJobIds.delete(id);
    }
  });
  updateQueueSelectionUI();
}

function updateQueueSelectionUI() {
  const count = selectedJobIds.size;
  const wrap = $('#queueSelectedActionsWrap');
  const badge = $('#queueSelectedCountBadge');
  const selectAllCb = $('#queueSelectAllCb');
  const allCbs = document.querySelectorAll('.queue-job-cb');
  const mainBtn = $('#btnToggleQueuePause');

  if (wrap) {
    wrap.style.display = count > 0 ? 'inline-flex' : 'none';
  }
  if (badge) {
    badge.textContent = `${count} selected`;
  }
  if (selectAllCb && allCbs.length > 0) {
    selectAllCb.checked = Array.from(allCbs).every(cb => cb.checked);
  }

  // Connect pause toggle button to selected jobs when any are selected
  if (mainBtn) {
    if (count > 0) {
      mainBtn.textContent = `⏸ Pause Selected (${count})`;
      mainBtn.style.borderColor = '#f59e0b';
      mainBtn.style.color = '#fbbf24';
      mainBtn.title = `Pause the ${count} selected job(s)`;
    } else {
      if (isQueueCurrentlyPaused) {
        mainBtn.textContent = '▶ Resume Queue';
        mainBtn.style.borderColor = '#10b981';
        mainBtn.style.color = '#6ee7b7';
        mainBtn.title = 'Resume processing remaining queued jobs';
      } else {
        mainBtn.textContent = '⏸ Pause Queue';
        mainBtn.style.borderColor = '#f59e0b';
        mainBtn.style.color = '#fbbf24';
        mainBtn.title = 'Pause queue to let current job finish and hold pending jobs';
      }
    }
  }

  // Highlight checked rows
  document.querySelectorAll('#queueTableBody tr').forEach(row => {
    const cb = row.querySelector('.queue-job-cb');
    if (cb && cb.checked) {
      row.style.background = 'rgba(245,158,11,0.08)';
    } else {
      row.style.background = '';
    }
  });
}

async function handleQueuePauseBtnClick() {
  if (selectedJobIds.size > 0) {
    await pauseSelectedJobs();
  } else {
    await toggleQueuePause();
  }
}

async function pauseSelectedJobs() {
  if (selectedJobIds.size === 0) return;
  const ids = Array.from(selectedJobIds);
  try {
    const res = await fetch('/api/jobs/batch-pause', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_ids: ids })
    });
    const data = await res.json();
    await loadJobs();
  } catch (e) {
    alert('Error pausing selected jobs: ' + e.message);
  }
}

async function resumeSelectedJobs() {
  if (selectedJobIds.size === 0) return;
  const ids = Array.from(selectedJobIds);
  try {
    const res = await fetch('/api/jobs/batch-resume', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_ids: ids })
    });
    const data = await res.json();
    await loadJobs();
  } catch (e) {
    alert('Error resuming selected jobs: ' + e.message);
  }
}

async function cancelSelectedJobs() {
  if (selectedJobIds.size === 0) return;
  const ids = Array.from(selectedJobIds);
  if (confirm(`Cancel ${ids.length} selected job(s)?`)) {
    try {
      const res = await fetch('/api/jobs/batch-cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_ids: ids })
      });
      selectedJobIds.clear();
      await loadJobs();
    } catch (e) {
      alert('Error cancelling selected jobs: ' + e.message);
    }
  }
}

async function updateQueueStatusDisplay() {
  try {
    const res = await fetch('/api/queue/status');
    const data = await res.json();
    isQueueCurrentlyPaused = data.paused;
    const badge = $('#queueStatusBadge');
    if (badge) {
      if (data.paused) {
        badge.textContent = '⏸ PAUSED';
        badge.style.background = 'rgba(245,158,11,0.15)';
        badge.style.color = '#fbbf24';
        badge.style.borderColor = '#f59e0b';
      } else {
        badge.textContent = '● RUNNING';
        badge.style.background = 'rgba(16,185,129,0.15)';
        badge.style.color = '#6ee7b7';
        badge.style.borderColor = '#10b981';
      }
    }
    updateQueueSelectionUI();
  } catch (e) {
    // ignore
  }
}

async function toggleQueuePause() {
  const endpoint = isQueueCurrentlyPaused ? '/api/queue/resume' : '/api/queue/pause';
  try {
    await fetch(endpoint, { method: 'POST' });
    await updateQueueStatusDisplay();
    await loadJobs();
  } catch (e) {
    alert('Failed to toggle queue pause: ' + e.message);
  }
}

async function pauseJob(jobId) {
  try {
    await fetch(`/api/jobs/${jobId}/pause`, { method: 'POST' });
    loadJobs();
  } catch (e) {
    alert('Error pausing job: ' + e.message);
  }
}

async function resumeJob(jobId) {
  try {
    await fetch(`/api/jobs/${jobId}/resume`, { method: 'POST' });
    loadJobs();
  } catch (e) {
    alert('Error resuming job: ' + e.message);
  }
}

async function cancelJob(jobId) {
  if (confirm(`Cancel Job #${jobId}?`)) {
    try {
      await fetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' });
      selectedJobIds.delete(jobId);
      loadJobs();
    } catch (e) {
      alert('Error cancelling job: ' + e.message);
    }
  }
}

async function loadJobs() {
  const tbody = $('#queueTableBody');
  updateQueueStatusDisplay();
  try {
    const res = await fetch('/api/jobs');
    const jobs = await res.json();

    if (!jobs.length) {
      tbody.innerHTML = '<tr><td colspan="8" class="muted">No background jobs active or completed.</td></tr>';
      updateQueueSelectionUI();
      return;
    }

    tbody.innerHTML = jobs.map(j => {
      const isSelected = selectedJobIds.has(j.id);
      let actionButtons = '';
      if (j.status === 'running') {
        actionButtons = `
          <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#f59e0b; color:#fbbf24" onclick="pauseJob(${j.id})" title="Pause this job">⏸</button>
          <button class="danger" style="padding:4px 8px; font-size:0.75rem" onclick="cancelJob(${j.id})" title="Cancel this job">✕</button>
        `;
      } else if (j.status === 'queued') {
        actionButtons = `
          <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#f59e0b; color:#fbbf24" onclick="pauseJob(${j.id})" title="Hold this job">⏸</button>
          <button class="danger" style="padding:4px 8px; font-size:0.75rem" onclick="cancelJob(${j.id})" title="Cancel this job">✕</button>
        `;
      } else if (j.status === 'paused') {
        actionButtons = `
          <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#10b981; color:#6ee7b7" onclick="resumeJob(${j.id})" title="Resume this job">▶</button>
          <button class="danger" style="padding:4px 8px; font-size:0.75rem" onclick="cancelJob(${j.id})" title="Cancel this job">✕</button>
        `;
      } else {
        actionButtons = '<span class="muted" style="font-size:0.8rem">—</span>';
      }

      return `
      <tr style="${isSelected ? 'background:rgba(245,158,11,0.08)' : ''}">
        <td style="width:40px; text-align:center">
          <input type="checkbox" class="queue-job-cb" data-id="${j.id}" ${isSelected ? 'checked' : ''} onchange="toggleJobSelect(${j.id}, this.checked)" style="width:16px; height:16px; accent-color:#f59e0b; cursor:pointer; margin:0">
        </td>
        <td>#${j.id}</td>
        <td><strong>${escapeHtml(j.job_type.replace('_', ' ').toUpperCase())}</strong></td>
        <td>
          ${escapeHtml(j.stage)}
          <div class="progress-bar-wrap">
            <div class="progress-bar-fill" style="width:${j.progress}%"></div>
          </div>
        </td>
        <td><strong>${j.progress}%</strong></td>
        <td><span class="badge ${j.status}">${j.status}</span></td>
        <td><small class="muted">${formatTimeAgo(j.created_at)}</small></td>
        <td><div style="display:flex; gap:6px">${actionButtons}</div></td>
      </tr>
    `;
    }).join('');
    updateQueueSelectionUI();
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="8" style="color:#ef4444">Error loading jobs: ${e.message}</td></tr>`;
  }
}

// Generated Shorts Gallery
let selectedClipIds = new Set();
let globalBurnSubtitles = true;

function toggleSubtitlesSetting() {
  globalBurnSubtitles = !globalBurnSubtitles;
  const statusSpan = $('#subtitlesStatusText');
  const btn = $('#subtitleToggleBtn');
  if (statusSpan) {
    statusSpan.textContent = globalBurnSubtitles ? 'ON' : 'OFF';
    statusSpan.style.color = globalBurnSubtitles ? '#34d399' : '#f87171';
  }
  if (btn) {
    btn.title = globalBurnSubtitles ? 'Subtitles: ON (bold 9:16 viral captions)' : 'Subtitles: OFF (clean footage, no captions)';
  }
}

function toggleClipSelect(clipId, isChecked) {
  if (isChecked) {
    selectedClipIds.add(clipId);
  } else {
    selectedClipIds.delete(clipId);
  }
  updateSelectionUI();
}

function toggleSelectAllInView() {
  const cbs = document.querySelectorAll('.clip-select-cb');
  if (!cbs.length) return;

  const allSelected = Array.from(cbs).every(cb => cb.checked);
  cbs.forEach(cb => {
    const id = parseInt(cb.dataset.id, 10);
    cb.checked = !allSelected;
    if (!allSelected) {
      selectedClipIds.add(id);
    } else {
      selectedClipIds.delete(id);
    }
  });
  updateSelectionUI();
}

function updateSelectionUI() {
  const count = selectedClipIds.size;
  const badge = $('#selectedCountBadge');
  if (badge) badge.textContent = count;

  const selectAllBtn = $('#selectAllBtn');
  if (selectAllBtn) {
    const cbs = document.querySelectorAll('.clip-select-cb');
    const allSelected = cbs.length > 0 && Array.from(cbs).every(cb => cb.checked);
    selectAllBtn.innerHTML = allSelected ? '☒ Deselect All' : '☑ Select All';
  }

  const renderBtn = $('#renderSelectedBtn');
  if (renderBtn) {
    renderBtn.innerHTML = `🚀 Render All Selected (<span id="selectedCountBadge">${count}</span>)`;
    if (count > 0) {
      renderBtn.style.boxShadow = '0 0 20px rgba(99,102,241,0.6)';
    } else {
      renderBtn.style.boxShadow = '0 0 15px rgba(99,102,241,0.3)';
    }
  }

  // Update card border highlights and card render button text
  document.querySelectorAll('.short-card').forEach(card => {
    const cb = card.querySelector('.clip-select-cb');
    const cardRenderBtn = card.querySelector('.card-render-btn');
    if (cb && cb.checked) {
      card.style.borderColor = '#6366f1';
      card.style.boxShadow = '0 0 16px rgba(99,102,241,0.35)';
      if (cardRenderBtn && count > 1) {
        cardRenderBtn.innerHTML = `🚀 Render (${count} Selected)`;
        cardRenderBtn.style.background = 'linear-gradient(135deg, #4f46e5, #7c3aed)';
        cardRenderBtn.style.color = '#fff';
      }
    } else {
      card.style.borderColor = '#23283b';
      card.style.boxShadow = 'none';
      if (cardRenderBtn) {
        const hasRendered = cardRenderBtn.getAttribute('data-has-rendered') === '1';
        cardRenderBtn.innerHTML = hasRendered ? '🔄 Re-render' : '⚡ Render 9:16';
        cardRenderBtn.style.background = '';
        cardRenderBtn.style.color = '';
      }
    }
  });
}

function handleCardRenderClick(id) {
  if (selectedClipIds.has(id) && selectedClipIds.size > 1) {
    renderSelectedShorts();
  } else {
    renderClipNow(id);
  }
}

async function renderSelectedShorts() {
  const cbs = document.querySelectorAll('.clip-select-cb');
  if (selectedClipIds.size === 0) {
    if (!cbs.length) {
      alert('No clips available in this view to render.');
      return;
    }
    if (confirm(`No clips are currently selected. Would you like to select all ${cbs.length} clip(s) in this view and render them now?`)) {
      toggleSelectAllInView();
    } else {
      return;
    }
  }

  const clipIds = Array.from(selectedClipIds);
  const subText = globalBurnSubtitles ? 'with synchronized bold viral subtitles' : 'WITHOUT subtitles (clean video)';
  const confirmMsg = `Ready to render ${clipIds.length} selected Short(s) ${subText}?\n\nThis will generate 1080x1920 9:16 vertical videos in their respective folders.`;
  if (!confirm(confirmMsg)) return;

  const btn = $('#renderSelectedBtn');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '⏳ Submitting render jobs...';
  }

  try {
    const res = await fetch('/api/clips/render-selected', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        clip_ids: clipIds,
        burn_subtitles: globalBurnSubtitles
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Batch render failed');

    alert(`🚀 ${data.message}\n\nSwitching to Processing Queue to track real-time progress.`);
    selectedClipIds.clear();
    await loadClips();
    switchTab('queue');
  } catch (e) {
    alert(`Render failed: ${e.message}`);
  } finally {
    if (btn) btn.disabled = false;
    updateSelectionUI();
  }
}

async function loadClips() {
  const grid = $('#shortsGrid');
  const filter = $('#shortsFilter')?.value || '';
  const tier = $('#tierFilter')?.value || '';
  try {
    const params = new URLSearchParams();
    if (filter) params.append('status', filter);
    if (tier) params.append('tier', tier);
    const url = `/api/clips${params.toString() ? '?' + params.toString() : ''}`;
    const res = await fetch(url);
    const clips = await res.json();

    if (!clips.length) {
      grid.innerHTML = '<p class="muted">No clips found matching this filter. Click "✨ Generate Shorts" in the Video Library!</p>';
      updateSelectionUI();
      return;
    }

    const tierBadges = {
      tier1: '<span class="badge" style="background:rgba(245, 158, 11, 0.2); color:#fbbf24; border:1px solid #fbbf24">🌟 Tier 1 (Best)</span>',
      tier2: '<span class="badge" style="background:rgba(99, 102, 241, 0.2); color:#818cf8; border:1px solid #818cf8">⚡ Tier 2 (Secondary)</span>',
      tier3: '<span class="badge" style="background:rgba(16, 185, 129, 0.2); color:#34d399; border:1px solid #34d399">🎬 Tier 3 (Footage)</span>'
    };

    grid.innerHTML = clips.map(c => {
      const isSelected = selectedClipIds.has(c.id);
      const isPublished = c.status === 'published';
      const tierBadge = tierBadges[c.tier] || tierBadges.tier1;
      const folderName = isPublished ? 'published' : (c.tier === 'tier2' ? 'tier2_secondary' : (c.tier === 'tier3' ? 'tier3_remaining' : 'tier1_best'));
      return `
      <div class="short-card" style="position:relative; ${isSelected ? 'border-color:#6366f1; box-shadow:0 0 16px rgba(99,102,241,0.35);' : ''}">
        <div class="card-media" onclick="openEditModal(${c.id})" style="cursor:pointer">
          ${c.rendered_video_url ? `
            <video src="${c.rendered_video_url}" preload="metadata" muted playsinline></video>
          ` : (c.thumbnail_url ? `
            <img src="${c.thumbnail_url}" alt="Thumbnail">
          ` : `
            <div style="font-size:2rem; color:#4f46e5">▶ 9:16</div>
          `)}

          <!-- Select Checkbox RIGHT BESIDE % Highlight Badge -->
          <div class="score-badge" style="display:flex; align-items:center; gap:8px; z-index:15" onclick="event.stopPropagation()">
            <input type="checkbox" class="clip-select-cb" data-id="${c.id}" ${isSelected ? 'checked' : ''} onchange="toggleClipSelect(${c.id}, this.checked)" style="width:16px; height:16px; accent-color:#6366f1; cursor:pointer; margin:0">
            <span style="font-weight:800; color:#fbbf24">🔥 ${Math.round(c.score)}%</span>
          </div>

          <div class="dur-badge">${formatDuration(c.duration_seconds)} (${c.duration_seconds.toFixed(1)}s)</div>

          ${isPublished ? `
            <div style="position:absolute; bottom:8px; left:8px; background:rgba(16,185,129,0.95); color:#fff; font-size:0.75rem; font-weight:800; padding:3px 8px; border-radius:6px; z-index:5; display:inline-flex; align-items:center; gap:4px">
              ✓ Published
            </div>
          ` : ''}
        </div>
        <div class="card-body">
          <div style="display:flex; justify-content:space-between; align-items:center">
            ${isPublished ? '<span class="badge" style="background:rgba(16,185,129,0.25); color:#34d399; border:1px solid #10b981; font-weight:700">🚀 PUBLISHED</span>' : tierBadge}
            <small class="muted" style="font-size:0.75rem">${folderName}/</small>
          </div>
          <div class="card-title">${escapeHtml(c.selected_title)}</div>
          <div class="card-reasons">
            ${c.score_reasons.slice(0, 2).map(r => `<span class="reason-pill">${escapeHtml(r)}</span>`).join('')}
          </div>
          <div style="margin-top:4px">
            <span class="badge ${c.status}">${c.status}</span>
            <small class="muted" style="margin-left:6px">${c.crop_preset === 'center_crop' ? 'Full 9:16 Crop' : c.crop_preset}</small>
            <small class="muted" style="margin-left:6px">${c.burn_subtitles !== false ? '🔤 Subs' : '🚫 No Subs'}</small>
            ${c.youtube_url ? `
              <a href="${c.youtube_url}" target="_blank" style="color:#60a5fa; font-size:0.78rem; text-decoration:none; margin-left:8px; font-weight:600" onclick="event.stopPropagation()">▶ YouTube</a>
            ` : ''}
          </div>
          <div class="card-actions">
            <button class="primary" style="flex:1; padding:6px 10px; font-size:0.8rem" onclick="openEditModal(${c.id})">
              ▶ Preview & Edit
            </button>
            <button class="secondary card-render-btn" data-id="${c.id}" data-has-rendered="${c.has_rendered_video ? '1' : '0'}" style="padding:6px 10px; font-size:0.8rem" onclick="handleCardRenderClick(${c.id})" title="${c.has_rendered_video ? 'Re-render Short' : 'Render 9:16 Short'}">
              ${c.has_rendered_video ? '🔄 Re-render' : '⚡ Render 9:16'}
            </button>
          </div>
        </div>
      </div>
    `;
    }).join('');
    updateSelectionUI();
    updateWaitingShortsBadge();
  } catch (e) {
    grid.innerHTML = `<p style="color:#ef4444">Error loading clips: ${e.message}</p>`;
  }
}

async function updateWaitingShortsBadge() {
  try {
    const tier = $('#tierFilter')?.value || '';
    const res = await fetch(`/api/clips/waiting-summary${tier ? '?tier=' + tier : ''}`);
    const data = await res.json();
    const count = data.waiting || 0;

    const badge = $('#renderAllWaitingBadge');
    if (badge) badge.textContent = count;

    const dashBtn = $('#dashRenderAllBtn');
    const dashBadge = $('#dashWaitingBadge');
    if (dashBadge) dashBadge.textContent = count;
    if (dashBtn) {
      dashBtn.style.display = count > 0 ? 'inline-flex' : 'none';
    }

    const renderAllBtn = $('#renderAllWaitingBtn');
    if (renderAllBtn) {
      if (count === 0 && data.rendering === 0) {
        renderAllBtn.disabled = true;
        renderAllBtn.style.opacity = '0.6';
        renderAllBtn.innerHTML = `✓ All Shorts Rendered`;
      } else if (data.rendering > 0 && count === 0) {
        renderAllBtn.disabled = false;
        renderAllBtn.style.opacity = '1';
        renderAllBtn.innerHTML = `⏳ Rendering in Progress (${data.rendering})`;
      } else {
        renderAllBtn.disabled = false;
        renderAllBtn.style.opacity = '1';
        renderAllBtn.innerHTML = `🚀 Render All Waiting Shorts (<span id="renderAllWaitingBadge">${count}</span>)`;
      }
    }
  } catch (e) {
    console.error('Failed to update waiting shorts badge:', e);
  }
}

async function renderClipNow(id, burnSubs = null) {
  try {
    const useSubs = burnSubs !== null ? burnSubs : globalBurnSubtitles;
    const res = await fetch(`/api/clips/${id}/render?burn_subtitles=${useSubs}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Render error');
    alert(`9:16 Vertical Video render started (${useSubs ? 'with subtitles' : 'no subtitles'})! Check the Processing Queue tab.`);
    await updateWaitingShortsBadge();
    switchTab('queue');
  } catch (e) {
    alert(e.message);
  }
}

async function renderAllWaitingShorts() {
  const tier = $('#tierFilter')?.value || '';
  const btn = $('#renderAllWaitingBtn');
  const dashBtn = $('#dashRenderAllBtn');

  try {
    const summaryRes = await fetch(`/api/clips/waiting-summary${tier ? '?tier=' + tier : ''}`);
    const summary = await summaryRes.json();

    if (!summary.waiting) {
      if (summary.rendering > 0) {
        alert(`${summary.rendering} Short(s) are already actively rendering! Check the Processing Queue tab.`);
        switchTab('queue');
        return;
      }
      alert('All clips are already rendered! There are no clips waiting to get rendered.');
      return;
    }

    const scopeText = tier ? `in selected ${tier}` : 'across all tiers (Tier 1, Tier 2, Tier 3)';
    const confirmMsg = `Found ${summary.waiting} Short(s) waiting to get rendered ${scopeText}.\n\nLaunch 9:16 vertical render (1080x1920 center-crop + subtitles) for all ${summary.waiting} clips now?`;
    if (!confirm(confirmMsg)) return;

    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '⏳ Submitting render jobs...';
    }
    if (dashBtn) {
      dashBtn.disabled = true;
      dashBtn.textContent = '⏳ Queuing...';
    }

    const res = await fetch(`/api/clips/render-all${tier ? '?tier=' + tier : ''}`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to queue renders');

    alert(`🚀 ${data.message}\n\nSwitching to Processing Queue to monitor real-time rendering.`);
    await loadClips();
    switchTab('queue');
  } catch (e) {
    alert(`Batch render failed: ${e.message}`);
  } finally {
    await updateWaitingShortsBadge();
    if (dashBtn) dashBtn.disabled = false;
  }
}

async function renderAllUnrenderedInCurrentView() {
  return renderAllWaitingShorts();
}

// Modal Clip Editor
async function openEditModal(clipId) {
  currentClipId = clipId;
  try {
    const res = await fetch(`/api/clips/${clipId}`);
    const clip = await res.json();

    $('#modalClipHeader').textContent = `Short #${clip.id} · Score: ${Math.round(clip.score)}%`;
    $('#modalTitleInput').value = clip.selected_title || '';
    $('#modalDescInput').value = clip.description || '';
    $('#modalTagsInput').value = clip.tags || '';
    $('#modalStartInput').value = clip.start_seconds;
    $('#modalEndInput').value = clip.end_seconds;
    $('#modalCropPreset').value = clip.crop_preset || 'center_crop';
    const burnSubCb = $('#modalBurnSubtitles');
    if (burnSubCb) burnSubCb.checked = (clip.burn_subtitles !== false);

    // Populate alternative AI titles
    const titleSelect = $('#modalTitleCandidates');
    titleSelect.innerHTML = '<option value="">Choose alternative title…</option>';
    if (clip.title_candidates && clip.title_candidates.length) {
      clip.title_candidates.forEach(t => {
        const opt = document.createElement('option');
        opt.value = t;
        opt.textContent = t;
        titleSelect.appendChild(opt);
      });
    }

    // Video Player
    const player = $('#modalVideoPlayer');
    if (clip.rendered_video_url) {
      player.src = clip.rendered_video_url;
      player.load();
    } else {
      player.src = '';
    }

    const em = $('#editModal');
    if (em) {
      em.style.display = 'flex';
      em.classList.add('open');
      em.classList.add('active');
    }
  } catch (e) {
    alert('Failed to load clip details: ' + e.message);
  }
}

function selectCandidateTitle(val) {
  if (val) $('#modalTitleInput').value = val;
}

function closeEditModal() {
  const em = $('#editModal');
  if (em) {
    em.classList.remove('open');
    em.classList.remove('active');
    em.style.display = 'none';
  }
  const player = $('#modalVideoPlayer');
  if (player) {
    player.pause();
    player.src = '';
  }
  currentClipId = null;
}

async function saveClipEdits() {
  if (!currentClipId) return;
  const burnSubCb = $('#modalBurnSubtitles');
  const payload = {
    selected_title: $('#modalTitleInput').value,
    description: $('#modalDescInput').value,
    tags: $('#modalTagsInput').value,
    crop_preset: $('#modalCropPreset').value,
    burn_subtitles: burnSubCb ? burnSubCb.checked : true,
    start_seconds: parseFloat($('#modalStartInput').value),
    end_seconds: parseFloat($('#modalEndInput').value)
  };
  try {
    const res = await fetch(`/api/clips/${currentClipId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) throw new Error('Failed to save clip');
    alert('Clip details saved!');
    loadClips();
  } catch (e) {
    alert(e.message);
  }
}

async function reRenderClip() {
  if (!currentClipId) return;
  await saveClipEdits();
  const burnSubCb = $('#modalBurnSubtitles');
  const useSubs = burnSubCb ? burnSubCb.checked : true;
  await renderClipNow(currentClipId, useSubs);
  closeEditModal();
}

async function approveCurrentClip() {
  if (!currentClipId) return;
  try {
    const res = await fetch(`/api/clips/${currentClipId}/approve`, { method: 'POST' });
    if (!res.ok) throw new Error('Approval failed');
    alert('✓ Clip approved! It is now available in Export & Publish and YouTube Scheduler.');
    closeEditModal();
    refreshDashboard();
    if (activeTab === 'shorts') loadClips();
    else if (activeTab === 'approval') loadApprovalQueue();
    else if (activeTab === 'scheduler') loadSchedulerView();
  } catch (e) {
    alert(e.message);
  }
}

async function deleteCurrentClip() {
  if (!currentClipId) return;
  if (confirm('Delete this clip and its generated media?')) {
    await fetch(`/api/clips/${currentClipId}`, { method: 'DELETE' });
    closeEditModal();
    loadClips();
    refreshDashboard();
  }
}

// Approval Centre
async function loadApprovalQueue() {
  const container = $('#approvalContainer');
  try {
    const res = await fetch('/api/clips');
    const allClips = await res.json();
    const pendingClips = allClips.filter(c => c.status === 'ready' || c.status === 'candidate');

    if (!pendingClips.length) {
      container.innerHTML = `
        <div class="panel" style="text-align:center; padding:48px 24px">
          <h2 style="color:#34d399">✓ All Clear</h2>
          <p class="muted">No clips pending approval right now. All generated shorts have been reviewed!</p>
        </div>
      `;
      return;
    }

    container.innerHTML = pendingClips.map(c => `
      <div class="panel" style="margin-bottom:24px">
        <div style="display:grid; grid-template-columns: 280px 1fr; gap:24px">
          <div class="card-media" style="border-radius:8px">
            ${c.rendered_video_url ? `
              <video src="${c.rendered_video_url}" controls playsinline style="width:100%; height:100%; object-fit:contain"></video>
            ` : `
              <div style="text-align:center; padding:20px; color:#9ca3af">
                <p>Not rendered yet.</p>
                <button class="primary" style="margin-top:10px" onclick="renderClipNow(${c.id})">⚡ Render Short</button>
              </div>
            `}
          </div>
          <div style="display:flex; flex-direction:column; gap:12px">
            <div style="display:flex; justify-content:space-between; align-items:flex-start">
              <div>
                <p class="eyebrow">SOURCE: ${escapeHtml(c.source_video_name)}</p>
                <h2>${escapeHtml(c.selected_title)}</h2>
              </div>
              <span class="badge ${c.status}">${c.status}</span>
            </div>

            <p style="font-size:0.9rem; color:#e5e7eb; background:rgba(255,255,255,0.03); padding:10px 14px; border-radius:6px">
              <strong>Transcript Excerpt:</strong> "${escapeHtml(c.transcript_segment)}"
            </p>

            <div class="card-reasons">
              ${c.score_reasons.map(r => `<span class="reason-pill">✦ ${escapeHtml(r)}</span>`).join('')}
            </div>

            <div style="margin-top:auto; display:flex; gap:12px; padding-top:16px; border-top:1px solid #23283b">
              <button class="success" onclick="quickApproveClip(${c.id})">✓ Approve & Make Ready for Publish</button>
              <button class="secondary" onclick="openEditModal(${c.id})">✎ Edit Details</button>
              <button class="danger" onclick="quickRejectClip(${c.id})">✗ Reject</button>
            </div>
          </div>
        </div>
      </div>
    `).join('');
  } catch (e) {
    container.innerHTML = `<p style="color:#ef4444">Error loading approval queue: ${e.message}</p>`;
  }
}

async function quickApproveClip(id) {
  try {
    const res = await fetch(`/api/clips/${id}/approve`, { method: 'POST' });
    if (!res.ok) throw new Error('Approval failed');
    loadApprovalQueue();
    refreshDashboard();
  } catch (e) {
    alert(e.message);
  }
}

async function quickRejectClip(id) {
  try {
    const res = await fetch(`/api/clips/${id}/reject`, { method: 'POST' });
    if (!res.ok) throw new Error('Rejection failed');
    loadApprovalQueue();
    refreshDashboard();
  } catch (e) {
    alert(e.message);
  }
}

// Export & Publish Tab
async function loadPublishClips() {
  const tbody = $('#publishTableBody');
  const clearBtn = $('#clearPublishedBtn');
  try {
    const res = await fetch('/api/clips?status=approved');
    const approvedClips = await res.json();

    const res2 = await fetch('/api/clips?status=published');
    const publishedClips = await res2.json();

    const res3 = await fetch('/api/clips?status=scheduled');
    const scheduledClips = await res3.json();

    const all = [...approvedClips, ...scheduledClips, ...publishedClips];

    if (clearBtn) {
      if (publishedClips.length > 0) {
        clearBtn.style.display = 'inline-flex';
        clearBtn.textContent = `🧹 Clear All Published (${publishedClips.length})`;
      } else {
        clearBtn.style.display = 'none';
      }
    }

    if (!all.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No approved, scheduled, or published clips found. Review and approve clips in the Approval Centre first.</td></tr>';
      return;
    }

    tbody.innerHTML = all.map(c => {
      const isPublished = c.status === 'published';
      const isScheduled = c.status === 'scheduled';
      const folderName = isPublished ? 'published/' : (c.tier === 'tier2' ? 'tier2_secondary/' : (c.tier === 'tier3' ? 'tier3_remaining/' : 'tier1_best/'));
      const tierBadge = isPublished
        ? '<span class="badge" style="background:rgba(16,185,129,0.25); color:#34d399; border:1px solid #10b981; font-weight:700">🚀 PUBLISHED</span>'
        : (isScheduled
          ? '<span class="badge" style="background:rgba(168,85,247,0.25); color:#c084fc; border:1px solid #a855f7; font-weight:700">⏰ SCHEDULED</span>'
          : (c.tier === 'tier2' ? '<span class="badge" style="background:rgba(99,102,241,0.2); color:#818cf8">Tier 2</span>' : (c.tier === 'tier3' ? '<span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399">Tier 3</span>' : '<span class="badge" style="background:rgba(245,158,11,0.2); color:#fbbf24">Tier 1</span>')));

      const statusBadge = isPublished
        ? '<span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399; border:1px solid #10b981; font-weight:700">✓ On YouTube</span>'
        : (isScheduled
          ? `<span class="badge" style="background:rgba(168,85,247,0.2); color:#c084fc; font-weight:600">⏰ ${formatDateTime(c.scheduled_at)}</span>`
          : `<span class="badge approved">${escapeHtml(c.approved_by || 'Admin')}</span>`);

      return `
      <tr style="${isPublished ? 'background:rgba(16,185,129,0.04);' : (isScheduled ? 'background:rgba(168,85,247,0.04);' : '')}">
        <td style="width:120px">
          ${c.rendered_video_url ? `
            <video src="${c.rendered_video_url}" muted style="width:70px; aspect-ratio:9/16; border-radius:4px; object-fit:cover"></video>
          ` : '—'}
        </td>
        <td>
          <div style="display:flex; align-items:center; gap:6px; margin-bottom:4px">
            ${tierBadge}
            <small class="muted">${folderName}</small>
          </div>
          <strong>${escapeHtml(c.selected_title)}</strong><br>
          <small class="muted">${escapeHtml(c.tags)}</small>
        </td>
        <td>${formatDuration(c.duration_seconds)} <small class="muted">(${c.duration_seconds.toFixed(1)}s)</small></td>
        <td>${statusBadge}</td>
        <td>
          <a href="/api/clips/${c.id}/download" download class="primary" style="text-decoration:none; display:inline-flex; align-items:center; gap:4px; padding:6px 12px; font-size:0.8rem; border-radius:6px; color:#fff">
            ⤓ MP4 (1080x1920)
          </a>
          ${c.has_subtitles ? `
            <a href="/api/clips/${c.id}/subtitles" download class="ghost" style="text-decoration:none; display:inline-flex; margin-left:6px; padding:6px 10px; font-size:0.8rem; border-radius:6px">
              ⤓ SRT
            </a>
          ` : ''}
          <button class="secondary" style="margin-left:6px; padding:6px 10px; font-size:0.8rem" onclick="copyMetadata(${c.id})">
            📋 Copy Info
          </button>
        </td>
        <td>
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap">
            ${isPublished ? `
              <a href="${c.youtube_url || '#'}" target="_blank" class="primary" style="background:#10b981; text-decoration:none; display:inline-flex; align-items:center; gap:4px; padding:6px 12px; font-size:0.8rem; border-radius:6px; color:#fff">
                ✓ Live (Watch)
              </a>
            ` : (isScheduled ? `
              <button class="secondary" style="padding:6px 10px; font-size:0.8rem; border-color:#a855f7; color:#c084fc" onclick="openScheduleModal(${c.id}, true)" title="Change scheduled upload date/time on YouTube">
                ✏️ Reschedule
              </button>
              ${c.studio_url ? `
                <a href="${c.studio_url}" target="_blank" class="button ghost" style="padding:6px 8px; font-size:0.8rem; text-decoration:none; color:#38bdf8" title="Open YouTube Studio">
                  🛠 Studio
                </a>
              ` : ''}
            ` : `
              <button class="primary" style="background:#dc2626; padding:6px 10px; font-size:0.8rem" onclick="publishToYouTubePrompt(${c.id})">
                ▶ Publish Now
              </button>
              <button class="secondary" style="padding:6px 10px; font-size:0.8rem; border-color:#8b5cf6; color:#c4b5fd" onclick="openScheduleModal(${c.id}, false)">
                ⏰ Schedule
              </button>
            `)}
            <button class="danger" style="padding:6px 10px; font-size:0.8rem" onclick="deletePublishClip(${c.id})" title="Delete clip and remove local files to free disk space">
              🗑 Delete
            </button>
          </div>
        </td>
      </tr>
    `;
    }).join('');
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:#ef4444">Error loading export list: ${e.message}</td></tr>`;
  }
}

async function deletePublishClip(id) {
  if (!confirm('Are you sure you want to delete this clip? This will delete the 1080x1920 rendered video from local storage to free up disk space.')) return;
  try {
    const res = await fetch(`/api/clips/${id}`, { method: 'DELETE' });
    if (!res.ok) throw new Error('Delete failed');
    loadPublishClips();
    refreshDashboard();
    if (activeTab === 'shorts') loadClips();
  } catch (e) {
    alert('Delete error: ' + e.message);
  }
}

async function clearAllPublishedStorage() {
  if (!confirm('Delete ALL published videos from local storage? This removes the rendered local video files from the published/ folder while keeping your live YouTube videos safe.')) return;
  try {
    const res = await fetch('/api/clips/clear-published', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Clear failed');
    alert(`✓ Cleared ${data.deleted_count} published video(s) from local storage!`);
    loadPublishClips();
    refreshDashboard();
    if (activeTab === 'shorts') loadClips();
  } catch (e) {
    alert('Error clearing storage: ' + e.message);
  }
}

async function copyMetadata(id) {
  try {
    const res = await fetch(`/api/clips/${id}`);
    const c = await res.json();
    const text = `TITLE: ${c.selected_title}\n\nDESCRIPTION:\n${c.description}\n\nTAGS:\n${c.tags}`;
    await navigator.clipboard.writeText(text);
    alert('Copied Title, Description, and Tags to clipboard!');
  } catch (e) {
    alert('Clipboard copy failed: ' + e.message);
  }
}

async function publishToYouTubePrompt(id) {
  if (!confirm('Publish this Short directly to your YouTube channel as Public?\n\n(Local video files will be automatically deleted after upload to save storage)')) return;

  try {
    const res = await fetch(`/api/clips/${id}/publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ privacy_status: 'public' })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Publish failed');

    alert(`✓ Successfully published to YouTube as Public!\nLocal files cleaned up to save storage.\nWatch here: ${data.url}`);
    loadPublishClips();
    refreshDashboard();
    if (activeTab === 'shorts') loadClips();
  } catch (e) {
    alert(`YouTube Publishing: ${e.message}`);
  }
}

// Studio Settings
let authPollInterval = null;

async function startYouTubeAuthFlow() {
  const btn = $('#btnAuthYouTube');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Waiting for browser sign-in...';
  }
  try {
    const res = await fetch('/api/youtube/authorize', { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to start authorization');

    if (authPollInterval) clearInterval(authPollInterval);
    authPollInterval = setInterval(async () => {
      const sRes = await fetch('/api/settings');
      if (sRes.ok) {
        const s = await sRes.json();
        if (s.youtube_configured) {
          clearInterval(authPollInterval);
          authPollInterval = null;
          loadSettings();
          if (btn) {
            btn.disabled = false;
            btn.textContent = '✓ Connected!';
            btn.style.background = '#10b981';
          }
          alert('🎉 YouTube successfully connected to ClipRush!');
        }
      }
    }, 2000);
  } catch (e) {
    alert('Error starting YouTube authorization: ' + e.message);
    if (btn) {
      btn.disabled = false;
      btn.textContent = '🔑 Connect YouTube Account';
    }
  }
}

async function loadSettings() {
  try {
    const res = await fetch('/api/settings');
    const s = await res.json();
    if ($('#cfgModel')) $('#cfgModel').value = s.whisper_model || 'base';
    if ($('#cfgDevice')) $('#cfgDevice').value = s.compute_device || 'auto';
    if ($('#cfgCategory')) $('#cfgCategory').value = s.default_category || 'GTA 6';
    if ($('#cfgPreset')) $('#cfgPreset').value = s.crop_preset || 'blur_fill';
    if ($('#cfgSubtitleStyle')) $('#cfgSubtitleStyle').value = s.subtitle_style || 'bold_yellow';
    if ($('#cfgYtClientId') && s.google_client_id) $('#cfgYtClientId').value = s.google_client_id;
    if ($('#cfgYtRefreshToken') && s.google_refresh_token) $('#cfgYtRefreshToken').value = s.google_refresh_token;
    if ($('#cfgIgAccountId') && s.instagram_account_id) $('#cfgIgAccountId').value = s.instagram_account_id;
    if ($('#cfgIgAccessToken') && s.instagram_access_token) $('#cfgIgAccessToken').value = s.instagram_access_token;
    if ($('#cfgIgDefaultTags') && s.instagram_default_tags) $('#cfgIgDefaultTags').value = s.instagram_default_tags;
    if ($('#cfgB2Endpoint') && s.b2_endpoint) $('#cfgB2Endpoint').value = s.b2_endpoint;
    if ($('#cfgB2KeyId') && s.b2_key_id) $('#cfgB2KeyId').value = s.b2_key_id;
    if ($('#cfgB2AppKey') && s.b2_application_key) $('#cfgB2AppKey').value = s.b2_application_key;
    if ($('#cfgB2BucketName') && s.b2_bucket_name) $('#cfgB2BucketName').value = s.b2_bucket_name;
    if ($('#cfgB2PublicUrl') && s.b2_public_base_url) $('#cfgB2PublicUrl').value = s.b2_public_base_url;

    const btn = $('#btnAuthYouTube');
    const badge = $('#ytConfigStatusBadge');
    if (s.youtube_configured) {
      if (badge) badge.innerHTML = '<span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399; font-size:0.85rem; padding:4px 10px; border-radius:6px">🟢 YouTube Connected & Ready</span>';
      if (btn) {
        btn.textContent = '✓ Connected (Re-connect)';
        btn.style.background = '#10b981';
      }
    } else {
      if (badge) badge.innerHTML = '<span class="badge" style="background:rgba(239,68,68,0.2); color:#f87171; font-size:0.85rem; padding:4px 10px; border-radius:6px">🔴 Not Connected</span>';
      if (btn) {
        btn.textContent = '🔑 Connect YouTube Account';
        btn.style.background = '#dc2626';
      }
    }
  } catch (e) {
    console.error('Error loading settings:', e);
  }
}

async function saveSettings(e) {
  e.preventDefault();
  const payload = {
    whisper_model: $('#cfgModel').value,
    compute_device: $('#cfgDevice').value,
    default_category: $('#cfgCategory').value,
    crop_preset: $('#cfgPreset').value,
    subtitle_style: $('#cfgSubtitleStyle').value,
    google_client_id: $('#cfgYtClientId')?.value || undefined,
    google_client_secret: $('#cfgYtClientSecret')?.value || undefined,
    google_refresh_token: $('#cfgYtRefreshToken')?.value || undefined,
    instagram_account_id: $('#cfgIgAccountId')?.value || undefined,
    instagram_access_token: $('#cfgIgAccessToken')?.value || undefined,
    instagram_default_tags: $('#cfgIgDefaultTags')?.value || undefined,
    b2_endpoint: $('#cfgB2Endpoint')?.value || undefined,
    b2_key_id: $('#cfgB2KeyId')?.value || undefined,
    b2_application_key: $('#cfgB2AppKey')?.value || undefined,
    b2_bucket_name: $('#cfgB2BucketName')?.value || undefined,
    b2_public_base_url: $('#cfgB2PublicUrl')?.value || undefined
  };
  const statusEl = $('#settingsSaveStatus');
  try {
    const res = await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) throw new Error('Save failed');
    statusEl.textContent = '✓ Studio settings saved successfully!';
    statusEl.style.color = '#34d399';
    setTimeout(() => { statusEl.textContent = ''; }, 3000);
  } catch (err) {
    statusEl.textContent = 'Error: ' + err.message;
    statusEl.style.color = '#ef4444';
  }
}

// ==========================================
// Serial Stream Splitter (20 Clips / Batch)
// ==========================================
let currentActiveSeriesId = null;
let currentActiveSetNumber = 1;

async function loadSeriesView() {
  try {
    // 1. Populate videos dropdown
    const vRes = await fetch('/api/videos');
    const videos = await vRes.json();
    const vSel = $('#seriesVideoSelect');
    if (vSel) {
      const currentVal = vSel.value;
      vSel.innerHTML = '<option value="">Choose a video to create or resume stream series…</option>' +
        videos.filter(v => v.status === 'ready' || (v.duration_seconds && v.duration_seconds > 0)).map(v => `
          <option value="${v.id}">${escapeHtml(v.original_name)} (${formatDuration(v.duration_seconds)} · ${(v.size_bytes / 1024 / 1024).toFixed(1)} MB)</option>
        `).join('');
      if (currentVal) vSel.value = currentVal;
    }

    // 2. Load series list
    const sRes = await fetch('/api/series');
    const seriesList = await sRes.json();
    if (seriesList && seriesList.length > 0) {
      if (!currentActiveSeriesId) {
        currentActiveSeriesId = seriesList[0].id;
        if (vSel) vSel.value = seriesList[0].video_id;
      }
      renderActiveSeries(seriesList.find(s => s.id === currentActiveSeriesId) || seriesList[0]);
    } else {
      const container = $('#activeSeriesContainer');
      if (container) container.style.display = 'none';
    }
  } catch (e) {
    console.error('Error loading series view:', e);
  }
}

function onSeriesVideoSelectChanged() {
  const vidId = parseInt($('#seriesVideoSelect')?.value, 10);
  if (!vidId) return;
  fetch('/api/series').then(r => r.json()).then(list => {
    const found = list.find(s => s.video_id === vidId);
    if (found) {
      currentActiveSeriesId = found.id;
      renderActiveSeries(found);
    }
  });
}

async function initOrLoadSelectedSeries() {
  const vidId = parseInt($('#seriesVideoSelect')?.value, 10);
  if (!vidId) {
    alert('Please choose a video from the dropdown first.');
    return;
  }
  try {
    const res = await fetch('/api/series', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ video_id: vidId })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to initialize series');
    currentActiveSeriesId = data.id;
    renderActiveSeries(data);
  } catch (e) {
    alert(`Could not open series: ${e.message}`);
  }
}

async function renderActiveSeries(seriesData) {
  if (!seriesData) return;
  currentActiveSeriesId = seriesData.id;
  const container = $('#activeSeriesContainer');
  if (!container) return;
  container.style.display = 'block';

  $('#seriesTitleDisplay').textContent = seriesData.title;
  $('#seriesStatsLine').textContent = `Total Duration: ${seriesData.total_duration_hms} · Stream Sliced: ${seriesData.current_cursor_hms} (${seriesData.covered_percent}%) · Total Generated: ${seriesData.total_clips_generated} Shorts`;
  $('#seriesTimelineStart').textContent = `00:00:00 (Start)`;
  $('#seriesCoverageText').textContent = `${seriesData.covered_percent}% Sliced (${seriesData.current_cursor_hms} / ${seriesData.total_duration_hms})`;
  $('#seriesTimelineEnd').textContent = `${seriesData.total_duration_hms} (Total)`;
  $('#seriesProgressBar').style.width = `${Math.min(100, Math.max(0, seriesData.covered_percent))}%`;

  const isFullySliced = (seriesData.covered_percent >= 100) || 
    (seriesData.current_cursor_seconds >= seriesData.total_duration_seconds - 1) || 
    (seriesData.total_duration_seconds - seriesData.current_cursor_seconds < 45);

  const btnGen = $('#btnGenerateNextBatch');
  if (btnGen) {
    if (isFullySliced) {
      btnGen.disabled = true;
      btnGen.style.background = '#374151';
      btnGen.style.color = '#9ca3af';
      btnGen.style.cursor = 'not-allowed';
      btnGen.innerHTML = `✓ Stream Fully Sliced (${seriesData.total_clips_generated} Episodes)`;
    } else {
      btnGen.disabled = false;
      btnGen.style.background = '#8b5cf6';
      btnGen.style.color = '#fff';
      btnGen.style.cursor = 'pointer';
      const nextStart = seriesData.total_clips_generated + 1;
      const nextEnd = nextStart + 19;
      btnGen.innerHTML = `✨ Generate Next Set of 20 (<span id="nextPartsRangeLabel">Parts ${nextStart}–${nextEnd}</span>)`;
    }
  }

  // Render Set Pills
  const pillsWrap = $('#seriesSetPills');
  if (pillsWrap) {
    if (!seriesData.sets_summary || seriesData.sets_summary.length === 0) {
      pillsWrap.innerHTML = '<span class="muted" style="font-size:0.85rem">No sets generated yet. Click "Generate Next Set of 20" above!</span>';
    } else {
      const availableSets = seriesData.sets_summary.map(s => s.set_number);
      if (!availableSets.includes(currentActiveSetNumber)) {
        currentActiveSetNumber = seriesData.active_set_number || availableSets[0] || 1;
      }
      pillsWrap.innerHTML = seriesData.sets_summary.map(s => {
        const isCurrent = s.set_number === currentActiveSetNumber;
        const pubText = s.published_count > 0 ? ` · ${s.published_count} Published` : '';
        return `
          <button class="${isCurrent ? 'primary' : 'secondary'}" style="padding:6px 14px; font-size:0.85rem; border-radius:20px" onclick="selectSeriesSet(${s.set_number})">
            Set ${s.set_number} (${s.parts_label}${pubText})
          </button>
        `;
      }).join('');
    }
  }

  $('#renderSetBtnLabel').textContent = `Set ${currentActiveSetNumber}`;
  loadSeriesClipsForSet(seriesData.id, currentActiveSetNumber);
}

function selectSeriesSet(setNum) {
  currentActiveSetNumber = setNum;
  $('#renderSetBtnLabel').textContent = `Set ${setNum}`;
  $$('#seriesSetPills button').forEach(btn => {
    if (btn.textContent.includes(`Set ${setNum}`)) {
      btn.className = 'primary';
    } else {
      btn.className = 'secondary';
    }
  });
  if (currentActiveSeriesId) {
    loadSeriesClipsForSet(currentActiveSeriesId, setNum);
  }
}

async function loadSeriesClipsForSet(seriesId, setNum) {
  const tbody = $('#seriesClipsTableBody');
  if (!tbody) return;
  tbody.innerHTML = '<tr><td colspan="6" class="muted">Loading Set clips…</td></tr>';
  try {
    const res = await fetch(`/api/series/${seriesId}/clips?set_number=${setNum}`);
    const clips = await res.json();
    if (!clips || clips.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No clips generated for this set yet.</td></tr>';
      return;
    }
    tbody.innerHTML = clips.map(c => {
      const isPublished = c.status === 'published';
      const isScheduled = c.status === 'scheduled';
      const isRendered = c.has_rendered_video;
      const isApproved = c.status === 'approved';
      return `
        <tr style="${isPublished ? 'background:rgba(16,185,129,0.04);' : (isScheduled ? 'background:rgba(168,85,247,0.04);' : '')}">
          <td>
            <span class="badge" style="background:#8b5cf6; color:#fff; font-weight:700; padding:4px 10px; border-radius:6px; font-size:0.85rem">
              Part #${c.series_part_number || c.id}
            </span>
          </td>
          <td>
            <small style="font-family:monospace; color:#cbd5e1">
              ${formatDuration(c.start_seconds)} → ${formatDuration(c.end_seconds)}
            </small>
          </td>
          <td>
            <strong>${escapeHtml(c.selected_title)}</strong><br>
            <small class="muted">${c.duration_seconds}s · Set #${c.series_set_number || 1}</small>
          </td>
          <td>${c.duration_seconds}s</td>
          <td>
            ${isPublished ? '<span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399; font-weight:600">✓ On YouTube</span>' :
              (isScheduled ? `<span class="badge" style="background:rgba(168,85,247,0.2); color:#c084fc; font-weight:600">⏰ ${formatDateTime(c.scheduled_at)}</span>` :
              (isApproved ? '<span class="badge ready">Approved</span>' :
              (isRendered ? '<span class="badge ready">Rendered 9:16 HD</span>' :
              `<span class="badge ${c.status}">${c.status}</span>`)))}
          </td>
          <td>
            <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap">
              ${isRendered ? `
                <button class="secondary" style="padding:4px 8px; font-size:0.75rem" onclick="openApprovalModal(${c.id})" title="Preview 9:16 Vertical Video">
                  👁 Preview
                </button>
              ` : `
                <button class="primary" style="padding:4px 8px; font-size:0.75rem" onclick="renderSingleSeriesClip(${c.id})">
                  ⚡ Render 9:16
                </button>
              `}

              ${isPublished ? `
                <a href="${c.youtube_url || '#'}" target="_blank" class="button secondary" style="padding:4px 8px; font-size:0.75rem; text-decoration:none; color:#38bdf8" title="Watch on YouTube">
                  ▶ View Live
                </a>
              ` : (isScheduled ? `
                <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#a855f7; color:#c084fc" onclick="openScheduleModal(${c.id}, true)" title="Change scheduled upload date/time on YouTube">
                  ✏️ Reschedule
                </button>
                ${c.studio_url ? `
                  <a href="${c.studio_url}" target="_blank" class="button secondary" style="padding:4px 8px; font-size:0.75rem; text-decoration:none; color:#38bdf8" title="Open in YouTube Studio Scheduler">
                    🛠 Studio
                  </a>
                ` : ''}
              ` : (isRendered ? `
                <button class="primary" style="padding:4px 8px; font-size:0.75rem; background:#dc2626" onclick="publishSeriesClip(${c.id})" title="Publish Short to YouTube directly as Public">
                  ▶ Publish Now
                </button>
                <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#8b5cf6; color:#c4b5fd" onclick="openScheduleModal(${c.id}, false)" title="Schedule release on YouTube Cloud">
                  ⏰ Schedule
                </button>
              ` : ''))}

              <button class="danger" style="padding:4px 8px; font-size:0.75rem" onclick="deleteSeriesClip(${c.id})" title="Delete clip and clean storage">
                🗑
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:#ef4444">Error loading clips: ${e.message}</td></tr>`;
  }
}

async function generateNextBatchForSeries() {
  if (!currentActiveSeriesId) {
    alert('Please select or open a stream series first.');
    return;
  }
  const btn = $('#btnGenerateNextBatch');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Slicing Stream…';
  }

  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/generate-batch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ batch_size: 20, min_dur: 50.0, max_dur: 180.0, target_clip_seconds: 75.0 })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Batch slicing failed');

    alert(`🎉 Successfully generated Set #${data.set_number} (${data.parts_range})!\n\n20 sequential clips created with 0% overlap.\nReady for 9:16 rendering and YouTube publishing.`);
    currentActiveSetNumber = data.set_number;
    const sRes = await fetch(`/api/series/${currentActiveSeriesId}`);
    const updatedSeries = await sRes.json();
    renderActiveSeries(updatedSeries);
  } catch (e) {
    alert(`Could not generate batch: ${e.message}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function renderCurrentSeriesSet() {
  if (!currentActiveSeriesId) return;
  const burnSubs = $('#seriesBurnSubtitles') ? $('#seriesBurnSubtitles').checked : true;
  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/render-set/${currentActiveSetNumber}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ burn_subtitles: burnSubs })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Render batch failed');
    alert(`⚡ Submitted ${data.submitted_for_render} clips in Set #${currentActiveSetNumber} for 9:16 HD rendering!\n\nTracking live jobs in Processing Queue.`);
    loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
  } catch (e) {
    alert(`Render error: ${e.message}`);
  }
}

async function renderSingleSeriesClip(clipId) {
  const burnSubs = $('#seriesBurnSubtitles') ? $('#seriesBurnSubtitles').checked : true;
  try {
    await fetch(`/api/clips/${clipId}/render?burn_subtitles=${burnSubs}`, { method: 'POST' });
    alert('Clip submitted for rendering! Progress tracked in Queue.');
    if (currentActiveSeriesId) loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
  } catch (e) {
    alert(`Render error: ${e.message}`);
  }
}

async function publishSeriesClip(clipId) {
  if (!confirm('Publish this Short directly to your YouTube channel as Public?\n\nUpon successful upload, local video files will be deleted automatically to free up disk space.')) return;
  try {
    const res = await fetch(`/api/clips/${clipId}/publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ privacy_status: 'public' })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Publish failed');
    alert(`🎉 Successfully Published to YouTube as Public!\n\nLive URL: ${data.url}\n\nLocal video file cleaned up automatically.`);
    if (currentActiveSeriesId) loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
  } catch (e) {
    alert(`Publish error: ${e.message}`);
  }
}

async function deleteSeriesClip(clipId) {
  if (!confirm('Delete this clip and remove any rendered files?')) return;
  try {
    await fetch(`/api/clips/${clipId}`, { method: 'DELETE' });
    if (currentActiveSeriesId) loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
  } catch (e) {
    alert(`Delete error: ${e.message}`);
  }
}

async function trimPublishedStreamStorage() {
  if (!currentActiveSeriesId) return;
  if (!confirm('Trim and delete the already-published stream footage from the source video to reclaim disk space?\n\nThis permanently cuts the published portion of the master stream using lossless FFmpeg stream-copy, freeing up gigabytes of storage.')) return;
  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/trim-published`, { method: 'POST' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Trim failed');
    alert(data.message || `Trim complete! Reclaimed ${data.reclaimed_mb} MB.`);
    const sRes = await fetch(`/api/series/${currentActiveSeriesId}`);
    const updatedSeries = await sRes.json();
    renderActiveSeries(updatedSeries);
  } catch (e) {
    alert(`Stream trim error: ${e.message}`);
  }
}

function formatDateTime(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  return d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

// Scheduling Handlers
let currentSchedulingClipId = null;
let isReschedulingMode = false;

function openScheduleModal(clipId, isEdit = false) {
  currentSchedulingClipId = clipId;
  isReschedulingMode = isEdit;
  const modal = $('#scheduleModal');
  if (!modal) return;

  fetch(`/api/clips/${clipId}`).then(r => r.json()).then(c => {
    $('#schedModalTitle').textContent = isEdit ? '✏️ Reschedule YouTube Short' : '⏰ Schedule YouTube Short';
    $('#schedModalSubtitle').textContent = isEdit 
      ? 'Update the scheduled publication time on YouTube without re-uploading the video.'
      : 'Select the exact date and time for YouTube to publish this Short publicly from its cloud servers.';
    $('#schedClipTitleDisplay').textContent = c.selected_title || `Clip #${clipId}`;

    const targetDt = c.scheduled_at ? new Date(c.scheduled_at) : new Date(Date.now() + 24 * 3600 * 1000);
    const yr = targetDt.getFullYear();
    const mo = String(targetDt.getMonth() + 1).padStart(2, '0');
    const da = String(targetDt.getDate()).padStart(2, '0');
    const hr = String(targetDt.getHours()).padStart(2, '0');
    const mi = String(targetDt.getMinutes()).padStart(2, '0');

    $('#clipSchedDate').value = `${yr}-${mo}-${da}`;
    $('#clipSchedTime').value = `${hr}:${mi}`;

    const studioWrap = $('#schedStudioLinkWrap');
    if (c.studio_url) {
      studioWrap.style.display = 'block';
      $('#schedStudioLink').href = c.studio_url;
    } else {
      studioWrap.style.display = 'none';
    }

    $('#btnConfirmSchedule').textContent = isEdit ? '💾 Update Schedule' : '⏰ Confirm & Schedule';
    modal.style.display = 'flex';
    modal.classList.add('open');
    modal.classList.add('active');
  });
}

function closeScheduleModal() {
  const modal = $('#scheduleModal');
  if (modal) {
    modal.classList.remove('open');
    modal.classList.remove('active');
    modal.style.display = 'none';
  }
  currentSchedulingClipId = null;
}

function applySchedPreset(daysAhead, timeStr) {
  const target = new Date(Date.now() + daysAhead * 24 * 3600 * 1000);
  const yr = target.getFullYear();
  const mo = String(target.getMonth() + 1).padStart(2, '0');
  const da = String(target.getDate()).padStart(2, '0');
  $('#clipSchedDate').value = `${yr}-${mo}-${da}`;
  $('#clipSchedTime').value = timeStr;
}

async function confirmScheduleClip() {
  if (!currentSchedulingClipId) return;
  const dateVal = $('#clipSchedDate').value;
  const timeVal = $('#clipSchedTime').value;
  if (!dateVal || !timeVal) {
    alert('Please choose both a date and a time.');
    return;
  }

  const dt = new Date(`${dateVal}T${timeVal}:00`);
  const isoUtc = dt.toISOString();

  const btn = $('#btnConfirmSchedule');
  btn.disabled = true;
  btn.textContent = '⏳ Processing with YouTube...';

  try {
    if (isReschedulingMode) {
      const res = await fetch(`/api/clips/${currentSchedulingClipId}/reschedule`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scheduled_at: isoUtc })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Reschedule failed');
      alert(`🎉 Successfully Rescheduled on YouTube to ${dt.toLocaleString()}!\n\nYouTube Cloud will publish it automatically.`);
    } else {
      const res = await fetch(`/api/clips/${currentSchedulingClipId}/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ privacy_status: 'private', scheduled_at: isoUtc })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Schedule failed');
      if (data.upload_limit_hit) {
        alert(`🎉 Short scheduled on Release Calendar!\n\n${data.message}\n\nScheduled for ${dt.toLocaleString()} with rendered video safely preserved on your PC.`);
      } else {
        alert(`🎉 Successfully Scheduled on YouTube for ${dt.toLocaleString()}!\n\nVideo uploaded to YouTube Cloud & local storage cleaned up.`);
      }
    }
    closeScheduleModal();
    if (activeTab === 'publish') loadPublishClips();
    if (activeTab === 'series') loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
    if (activeTab === 'scheduler') loadSchedulerView();
    refreshDashboard();
  } catch (e) {
    alert(`Scheduling error: ${e.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = isReschedulingMode ? '💾 Update Schedule' : '⏰ Confirm & Schedule';
  }
}

let batchModalClips = [];

async function openBatchScheduleModal() {
  if (!currentActiveSeriesId) {
    alert('Please open or select a series first.');
    return;
  }
  const modal = $('#batchScheduleModal');
  if (!modal) return;

  const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
  const yr = tomorrow.getFullYear();
  const mo = String(tomorrow.getMonth() + 1).padStart(2, '0');
  const da = String(tomorrow.getDate()).padStart(2, '0');
  if ($('#batchStartDate')) $('#batchStartDate').value = `${yr}-${mo}-${da}`;
  if ($('#batchMorningTime')) $('#batchMorningTime').value = '06:30';
  if ($('#batchEveningTime')) $('#batchEveningTime').value = '19:30';

  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/clips?set_number=${currentActiveSetNumber}`);
    if (res.ok) {
      batchModalClips = await res.json();
    } else {
      batchModalClips = [];
    }
  } catch (err) {
    console.error('Failed to fetch set clips for batch modal:', err);
    batchModalClips = [];
  }

  const clipCount = batchModalClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  const titleEl = $('#batchModalTitle');
  if (titleEl) {
    titleEl.textContent = `📅 Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts / ${daysCount} Days)`;
  }
  const subtitleEl = $('#batchModalSubtitle');
  if (subtitleEl) {
    subtitleEl.textContent = `Automatically distribute all ${clipCount} episodes in Set #${currentActiveSetNumber} across the next ${daysCount} days on YouTube (2 parts/day: morning & evening). Cloud-automated!`;
  }
  const previewLabel = $('#batchModalPreviewLabel');
  if (previewLabel) {
    previewLabel.textContent = `${daysCount}-Day Automated Schedule Preview (${clipCount} Parts)`;
  }
  const btn = $('#btnConfirmBatchSchedule');
  if (btn) {
    btn.textContent = `🚀 Upload & Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)`;
    btn.disabled = (clipCount === 0);
  }

  updateBatchSchedulePreview();
  modal.style.display = 'flex';
  modal.classList.add('open');
  modal.classList.add('active');
}

function closeBatchScheduleModal() {
  const modal = $('#batchScheduleModal');
  if (modal) {
    modal.classList.remove('open');
    modal.classList.remove('active');
    modal.style.display = 'none';
  }
}

function updateBatchSchedulePreview() {
  const startDateStr = $('#batchStartDate')?.value;
  const morningTime = $('#batchMorningTime')?.value || '06:30';
  const eveningTime = $('#batchEveningTime')?.value || '19:30';
  const previewBox = $('#batchSchedulePreviewList');
  if (!startDateStr || !previewBox) return;

  if (!batchModalClips || batchModalClips.length === 0) {
    previewBox.innerHTML = `<div class="muted" style="text-align:center; padding:15px">No clips found in Set #${currentActiveSetNumber}. Generate or render clips first.</div>`;
    return;
  }

  const baseDate = new Date(`${startDateStr}T00:00:00`);
  let lines = [];

  batchModalClips.forEach((c, idx) => {
    const partNo = c.series_part_number || (idx + 1);
    const dayOffset = Math.floor(idx / 2);
    const isEvening = (idx % 2) === 1;
    const slotTime = isEvening ? eveningTime : morningTime;
    const d = new Date(baseDate.getTime() + dayOffset * 24 * 3600 * 1000);
    const dateLabel = d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
    const slotLabel = isEvening ? `Evening Peak (${slotTime})` : `Morning / Lunch (${slotTime})`;
    const title = c.selected_title || `Short #${c.id}`;
    lines.push(`
      <div style="display:flex; justify-content:space-between; align-items:center; padding:4px 6px; border-bottom:1px solid #1e2436; font-size:0.78rem">
        <span style="color:#c4b5fd; font-weight:700">★ PART ${partNo} ★ <span style="color:#94a3b8; font-weight:normal; font-size:0.75rem">(${title.length > 25 ? title.slice(0, 25) + '…' : title})</span></span>
        <span style="color:#e2e8f0; font-family:monospace">${dateLabel} @ ${slotTime}</span>
        <span style="color:#a78bfa; font-size:0.72rem">${slotLabel}</span>
      </div>
    `);
  });
  previewBox.innerHTML = lines.join('');
}

async function confirmBatchScheduleSet() {
  if (!currentActiveSeriesId) return;
  const startDateStr = $('#batchStartDate')?.value;
  const morningTime = $('#batchMorningTime')?.value || '06:30';
  const eveningTime = $('#batchEveningTime')?.value || '19:30';
  const tzOffset = new Date().getTimezoneOffset();

  if (!startDateStr) {
    alert('Please choose a starting date.');
    return;
  }

  const clipCount = batchModalClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  if (!confirm(`🚀 Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)?\n\n- Starts: ${startDateStr}\n- Slots: ${morningTime} (Morning) & ${eveningTime} (Evening)\n- Frequency: 2 episodes per day\n- Local Timezone: UTC${tzOffset <= 0 ? '+' : '-'}${Math.floor(Math.abs(tzOffset)/60)}:${String(Math.abs(tzOffset)%60).padStart(2,'0')}\n\nClips will be scheduled on YouTube Cloud and Release Calendar.`)) return;

  const btn = $('#btnConfirmBatchSchedule');
  if (btn) {
    btn.disabled = true;
    btn.textContent = `⏳ Uploading & Scheduling ${clipCount} Parts...`;
  }

  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/schedule-set/${currentActiveSetNumber}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_date: startDateStr,
        morning_time: morningTime,
        evening_time: eveningTime,
        timezone_offset_minutes: tzOffset
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Batch schedule failed');

    let msg = `🎉 ${data.message || `Successfully scheduled ${data.scheduled_count} Shorts!`}`;
    if (data.upload_limit_hit) {
      msg += `\n\nℹ️ YouTube daily upload quota was reached on your channel. All remaining clips are safely kept on disk and organized on your Release Calendar!`;
    }
    if (data.errors && data.errors.length) {
      msg += `\n\nNotes:\n${data.errors.slice(0, 3).join('\n')}`;
    }
    alert(msg);
    closeBatchScheduleModal();
    loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
    const sRes = await fetch(`/api/series/${currentActiveSeriesId}`);
    if (sRes.ok) {
      const updated = await sRes.json();
      renderActiveSeries(updated);
    }
    refreshDashboard();
  } catch (e) {
    alert(`Batch schedule error: ${e.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = `🚀 Upload & Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)`;
    }
  }
}

// ==========================================
// DEDICATED YOUTUBE SCHEDULER PAGE
// ==========================================
let schedulerCalendarFilter = 'all';
let schedulerAllClips = [];
let schedulerSeriesList = [];
let schedulerActiveSetClips = [];

async function loadSchedulerView() {
  // 1. Load active series and set info for the Batch Scheduler
  try {
    const sRes = await fetch('/api/series');
    if (sRes.ok) {
      schedulerSeriesList = await sRes.json();
      populateSchedSeriesDropdown();
      populateSchedSetsDropdown();
      await loadSchedSetClips();
    }
  } catch (err) {
    console.warn('Could not load series for scheduler view:', err);
  }

  // Set default dates if empty
  const startDateInput = $('#pageBatchStartDate');
  if (startDateInput && !startDateInput.value) {
    const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
    const yr = tomorrow.getFullYear();
    const mo = String(tomorrow.getMonth() + 1).padStart(2, '0');
    const da = String(tomorrow.getDate()).padStart(2, '0');
    startDateInput.value = `${yr}-${mo}-${da}`;
  }

  // 2. Load Clips for dropdown & calendar
  try {
    const cRes = await fetch('/api/clips');
    if (cRes.ok) {
      schedulerAllClips = await cRes.json();
      renderSchedulerCalendar();
      populateSingleSchedDropdown();
      updateSchedulerBadge();
    }
  } catch (err) {
    console.warn('Could not load clips for scheduler:', err);
  }
}

function populateSchedSeriesDropdown() {
  const sel = $('#schedSeriesSelect');
  if (!sel || !schedulerSeriesList || schedulerSeriesList.length === 0) return;

  if (!currentActiveSeriesId) {
    const active = schedulerSeriesList.find(s => s.total_clips_generated > 0) || schedulerSeriesList[0];
    currentActiveSeriesId = active ? active.id : schedulerSeriesList[0].id;
  }

  sel.innerHTML = schedulerSeriesList.map(s => `
    <option value="${s.id}" ${s.id === currentActiveSeriesId ? 'selected' : ''}>
      ${s.title} (${s.total_clips_generated || 0} Shorts)
    </option>
  `).join('');
}

function populateSchedSetsDropdown() {
  const sel = $('#schedSetSelect');
  if (!sel) return;

  const currentSeries = schedulerSeriesList.find(s => s.id === currentActiveSeriesId);
  if (!currentSeries || !currentSeries.sets_summary || currentSeries.sets_summary.length === 0) {
    sel.innerHTML = '<option value="1">Set #1 (No clips yet)</option>';
    currentActiveSetNumber = 1;
    return;
  }

  const availableSets = currentSeries.sets_summary.map(s => s.set_number);
  if (!availableSets.includes(currentActiveSetNumber)) {
    currentActiveSetNumber = currentSeries.active_set_number || availableSets[0] || 1;
  }

  sel.innerHTML = currentSeries.sets_summary.map(s => `
    <option value="${s.set_number}" ${s.set_number === currentActiveSetNumber ? 'selected' : ''}>
      Set #${s.set_number} (${s.parts_label} · ${s.total_clips} Shorts)
    </option>
  `).join('');

  const statsBadge = $('#schedSetStatsBadge');
  if (statsBadge) {
    const activeSetSummary = currentSeries.sets_summary.find(s => s.set_number === currentActiveSetNumber);
    if (activeSetSummary) {
      statsBadge.textContent = `★ ${activeSetSummary.total_clips} Shorts total · ${activeSetSummary.scheduled_count} Scheduled · ${activeSetSummary.published_count} Published`;
    } else {
      statsBadge.textContent = '';
    }
  }
}

async function onSchedSeriesChanged() {
  const sel = $('#schedSeriesSelect');
  const newSeriesId = parseInt(sel?.value, 10);
  if (!newSeriesId) return;
  currentActiveSeriesId = newSeriesId;

  try {
    const sRes = await fetch(`/api/series/${currentActiveSeriesId}`);
    if (sRes.ok) {
      const fullSeries = await sRes.json();
      const idx = schedulerSeriesList.findIndex(s => s.id === currentActiveSeriesId);
      if (idx >= 0) schedulerSeriesList[idx] = fullSeries;
      populateSchedSetsDropdown();
      await loadSchedSetClips();
    }
  } catch (e) {
    console.error('Error switching scheduler series:', e);
  }
}

async function onSchedSetChanged() {
  const sel = $('#schedSetSelect');
  const newSetNum = parseInt(sel?.value, 10);
  if (!newSetNum) return;
  currentActiveSetNumber = newSetNum;
  await loadSchedSetClips();
}

async function loadSchedSetClips() {
  if (!currentActiveSeriesId) return;
  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/clips?set_number=${currentActiveSetNumber}`);
    if (res.ok) {
      schedulerActiveSetClips = await res.json();
    } else {
      schedulerActiveSetClips = [];
    }
  } catch (err) {
    console.error('Failed to load scheduler active set clips:', err);
    schedulerActiveSetClips = [];
  }

  const clipCount = schedulerActiveSetClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  // Update UI Elements
  const titleEl = $('#schedBatchTitle');
  if (titleEl) {
    titleEl.textContent = `🚀 Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Parts / ${daysCount} Days)`;
  }
  const subtitleEl = $('#schedBatchSubtitle');
  if (subtitleEl) {
    subtitleEl.textContent = `Distribute all ${clipCount} episodes of Set #${currentActiveSetNumber} across the next ${daysCount} days on YouTube (2 parts per day: morning & evening).`;
  }
  const badgeEl = $('#schedActiveSetBadge');
  if (badgeEl) {
    badgeEl.textContent = `Set #${currentActiveSetNumber} (${clipCount} Parts · ${daysCount} Days)`;
  }
  const previewLabel = $('#pageBatchPreviewLabel');
  if (previewLabel) {
    previewLabel.textContent = `${daysCount}-Day Automated Release Schedule Preview (${clipCount} Parts)`;
  }
  const btn = $('#btnPageConfirmBatchSchedule');
  if (btn) {
    btn.textContent = `🚀 Upload & Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)`;
    btn.disabled = (clipCount === 0);
  }

  updatePageBatchSchedulePreview();
}

function updatePageBatchSchedulePreview() {
  const startDateStr = $('#pageBatchStartDate')?.value;
  const morningTime = $('#pageBatchMorningTime')?.value || '06:30';
  const eveningTime = $('#pageBatchEveningTime')?.value || '19:30';
  const previewBox = $('#pageBatchPreviewList');
  if (!startDateStr || !previewBox) return;

  if (!schedulerActiveSetClips || schedulerActiveSetClips.length === 0) {
    previewBox.innerHTML = `<div class="muted" style="text-align:center; padding:15px">No clips found for Set #${currentActiveSetNumber}. Generate clips in Serial Splitter first.</div>`;
    return;
  }

  const baseDate = new Date(`${startDateStr}T00:00:00`);
  let lines = [];

  schedulerActiveSetClips.forEach((c, idx) => {
    const partNo = c.series_part_number || (idx + 1);
    const dayOffset = Math.floor(idx / 2);
    const isEvening = (idx % 2) === 1;
    const timeStr = isEvening ? eveningTime : morningTime;
    const slotLabel = isEvening ? 'Slot 2 (Evening Peak)' : 'Slot 1 (Morning / Lunch)';
    const d = new Date(baseDate.getTime() + dayOffset * 24 * 3600 * 1000);
    const dateFormatted = d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
    const clipTitle = c.selected_title || `Short #${c.id}`;

    lines.push(`
      <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 8px; border-bottom:1px solid #1e2436; font-size:0.8rem">
        <span style="color:#c4b5fd; font-weight:700">★ PART ${partNo} ★ <span style="color:#94a3b8; font-weight:normal; font-size:0.75rem">(${clipTitle.length > 25 ? clipTitle.slice(0, 25) + '…' : clipTitle})</span></span>
        <span style="color:#e2e8f0; font-family:monospace">${dateFormatted} @ ${timeStr}</span>
        <span style="color:#a78bfa; font-size:0.75rem">${slotLabel}</span>
      </div>
    `);
  });
  previewBox.innerHTML = lines.join('');
}

async function confirmPageBatchScheduleSet() {
  if (!currentActiveSeriesId) {
    alert('No active series found. Please ingest or select a stream series first.');
    return;
  }
  const startDateStr = $('#pageBatchStartDate')?.value;
  const morningTime = $('#pageBatchMorningTime')?.value || '06:30';
  const eveningTime = $('#pageBatchEveningTime')?.value || '19:30';
  const tzOffset = new Date().getTimezoneOffset();

  if (!startDateStr) {
    alert('Please choose a starting date.');
    return;
  }

  const clipCount = schedulerActiveSetClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  if (!confirm(`🚀 Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)?\n\n- Cadence: 2 videos per day\n- Starts: ${startDateStr}\n- Slots: ${morningTime} (Morning) & ${eveningTime} (Evening)\n- Local Timezone: UTC${tzOffset <= 0 ? '+' : '-'}${Math.floor(Math.abs(tzOffset)/60)}:${String(Math.abs(tzOffset)%60).padStart(2,'0')}\n\nVideos will upload to YouTube Cloud with exact release times. You can safely turn off your PC!`)) {
    return;
  }

  const btn = $('#btnPageConfirmBatchSchedule');
  if (btn) {
    btn.disabled = true;
    btn.textContent = `⏳ Uploading & Auto-Scheduling ${clipCount} Parts...`;
  }

  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/schedule-set/${currentActiveSetNumber}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_date: startDateStr,
        morning_time: morningTime,
        evening_time: eveningTime,
        timezone_offset_minutes: tzOffset
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to auto-schedule set');

    let msg = `🎉 Success!\n\n${data.message || `Scheduled: ${data.scheduled_count} videos.`}`;
    if (data.upload_limit_hit) {
      msg += `\n\nℹ️ YouTube daily upload quota was reached on your channel. All remaining clips are safely kept on disk and organized on your Release Calendar!`;
    }
    if (data.errors && data.errors.length > 0) {
      msg += `\n\nNotes:\n${data.errors.slice(0, 3).join('\n')}`;
    }
    alert(msg);
    await loadSchedulerView();
  } catch (err) {
    alert(`Auto-schedule error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = `🚀 Upload & Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Shorts across ${daysCount} Days)`;
    }
  }
}

async function clearActiveQueue() {
  if (!confirm('Clear all queued and running background jobs?\n\nThis will safely reset any stuck jobs and allow you to re-render fresh.')) return;
  try {
    const res = await fetch('/api/jobs/clear', { method: 'POST' });
    const data = await res.json();
    alert(`🧹 ${data.message}`);
    loadJobs();
    refreshDashboard();
    if (currentActiveSeriesId) loadSeriesClipsForSet(currentActiveSeriesId, currentActiveSetNumber);
  } catch (err) {
    alert(`Clear queue error: ${err.message}`);
  }
}

function populateSingleSchedDropdown() {
  const sel = $('#singleSchedClipSelect');
  if (!sel) return;
  // Include approved clips, scheduled clips, and rendered clips
  const candidates = schedulerAllClips.filter(c => 
    c.status !== 'published' && (c.status === 'approved' || c.status === 'scheduled' || c.has_rendered_video || c.rendered_video_url || c.rendered_video_name)
  );
  let opts = ['<option value="">-- Choose a Short to Schedule --</option>'];
  candidates.forEach(c => {
    const badge = c.series_part_number ? `[Part ${c.series_part_number}] ` : '';
    const isRendered = Boolean(c.has_rendered_video || c.rendered_video_url || c.rendered_video_name);
    const statusTag = c.status === 'scheduled' ? ' (Already Scheduled - Edit)' : (isRendered ? ' (Ready to Schedule)' : ' (Approved - Needs Render)');
    opts.push(`<option value="${c.id}">${badge}${c.selected_title || 'Short #' + c.id}${statusTag}</option>`);
  });
  sel.innerHTML = opts.join('');
}

function onSingleClipSelectChange() {
  const sel = $('#singleSchedClipSelect');
  const clipId = parseInt(sel?.value);
  if (!clipId) return;
  const c = schedulerAllClips.find(x => x.id === clipId);
  if (c && c.scheduled_at) {
    const dt = new Date(c.scheduled_at);
    const yr = dt.getFullYear();
    const mo = String(dt.getMonth() + 1).padStart(2, '0');
    const da = String(dt.getDate()).padStart(2, '0');
    const hr = String(dt.getHours()).padStart(2, '0');
    const mi = String(dt.getMinutes()).padStart(2, '0');
    $('#singleSchedDate').value = `${yr}-${mo}-${da}`;
    $('#singleSchedTime').value = `${hr}:${mi}`;
  } else {
    applySingleSchedPreset(1, '10:00');
  }
}

function applySingleSchedPreset(dayOffset, timeStr) {
  const targetDate = new Date(Date.now() + dayOffset * 24 * 3600 * 1000);
  const yr = targetDate.getFullYear();
  const mo = String(targetDate.getMonth() + 1).padStart(2, '0');
  const da = String(targetDate.getDate()).padStart(2, '0');
  const dEl = $('#singleSchedDate');
  const tEl = $('#singleSchedTime');
  if (dEl) dEl.value = `${yr}-${mo}-${da}`;
  if (tEl) tEl.value = timeStr;
}

async function confirmSingleScheduleClip() {
  const sel = $('#singleSchedClipSelect');
  const clipId = parseInt(sel?.value);
  if (!clipId) {
    alert('Please choose a Short to schedule.');
    return;
  }
  const dVal = $('#singleSchedDate')?.value;
  const tVal = $('#singleSchedTime')?.value;
  if (!dVal || !tVal) {
    alert('Please pick both date and time.');
    return;
  }

  const isoTarget = new Date(`${dVal}T${tVal}:00`).toISOString();
  const btn = $('#btnSingleConfirmSchedule');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Scheduling to YouTube Cloud...';
  }

  try {
    const c = schedulerAllClips.find(x => x.id === clipId);
    if (!c) throw new Error('Selected clip not found');
    const isRendered = Boolean(c.has_rendered_video || c.rendered_video_url || c.rendered_video_name);
    if (!isRendered && c.status !== 'scheduled') {
      alert('⚠️ This Short must be rendered before uploading to YouTube!\n\nPlease click "Render" in the Serial Splitter or Generated Shorts tab first, then return here to schedule.');
      if (btn) {
        btn.disabled = false;
        btn.textContent = '⏰ Confirm & Schedule Short';
      }
      return;
    }
    let res;
    if (c && c.status === 'scheduled') {
      res = await fetch(`/api/clips/${clipId}/reschedule`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scheduled_at: isoTarget })
      });
    } else {
      res = await fetch(`/api/clips/${clipId}/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ privacy_status: 'private', scheduled_at: isoTarget })
      });
    }
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Scheduling failed');
    if (data.upload_limit_hit) {
      alert(`🎉 Short scheduled on Release Calendar!\n\n${data.message}\n\nScheduled release time: ${isoTarget}`);
    } else {
      alert(`🎉 Short scheduled!\n\nRelease time: ${isoTarget}\n\nUploaded to YouTube's cloud servers. You can turn off your PC!`);
    }
    await loadSchedulerView();
  } catch (err) {
    alert(`Scheduling error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '⏰ Confirm & Schedule Short';
    }
  }
}

function filterSchedulerCalendar(filter) {
  schedulerCalendarFilter = filter;
  renderSchedulerCalendar();
}

function renderSchedulerCalendar() {
  const tbody = $('#schedulerTableBody');
  if (!tbody) return;

  let clips = schedulerAllClips.filter(c => {
    if (schedulerCalendarFilter === 'scheduled') return c.status === 'scheduled';
    if (schedulerCalendarFilter === 'published') return c.status === 'published';
    return c.status === 'scheduled' || c.status === 'published';
  });

  if (clips.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted" style="text-align:center; padding:28px">No ${schedulerCalendarFilter === 'all' ? 'scheduled or published' : schedulerCalendarFilter} Shorts yet. Use the controls above to schedule your Shorts!</td></tr>`;
    return;
  }

  clips.sort((a, b) => new Date(a.scheduled_at || 0) - new Date(b.scheduled_at || 0));

  tbody.innerHTML = clips.map(c => {
    const isScheduled = c.status === 'scheduled';
    const isPublished = c.status === 'published';
    const thumbUrl = c.thumbnail_name ? `/api/media/thumbnails/${c.thumbnail_name}` : '';
    const schedDateStr = c.scheduled_at ? formatDateTime(c.scheduled_at) : '—';
    const partBadge = c.series_part_number ? `<span style="background:linear-gradient(135deg, #7c3aed, #4f46e5); color:#fff; font-size:0.7rem; font-weight:700; padding:2px 6px; border-radius:4px; margin-right:6px">PART ${c.series_part_number}</span>` : '';

    return `
      <tr>
        <td style="width:70px">
          ${thumbUrl ? `<img src="${thumbUrl}" style="width:48px; aspect-ratio:9/16; object-fit:cover; border-radius:6px; border:1px solid #2e3552">` : '<div style="width:48px; aspect-ratio:9/16; background:#1e2436; border-radius:6px"></div>'}
        </td>
        <td>
          <div style="font-weight:600; color:#fff; font-size:0.9rem">${partBadge}${c.selected_title || 'Short #' + c.id}</div>
          <div style="font-size:0.75rem; color:#94a3b8; margin-top:2px">${c.duration_seconds?.toFixed(1)}s • ${c.category || 'GTA 6'}</div>
        </td>
        <td>
          <div style="font-family:monospace; font-size:0.85rem; color:#c4b5fd">${schedDateStr}</div>
          ${isScheduled ? (c.youtube_id ? '<div style="font-size:0.75rem; color:#38bdf8">☁️ YouTube Cloud Automated</div>' : '<div style="font-size:0.75rem; color:#fbbf24">📦 Release Calendar (Local Ready)</div>') : ''}
        </td>
        <td>
          <span class="sched-badge ${isScheduled ? 'scheduled' : (isPublished ? 'published' : 'ready')}">
            ${isScheduled ? (c.youtube_id ? '☁️ Scheduled' : '⏰ Scheduled (Local)') : (isPublished ? '✓ Live' : c.status)}
          </span>
        </td>
        <td>
          <a href="${c.studio_url || 'https://studio.youtube.com'}" target="_blank" class="button secondary" style="padding:4px 8px; font-size:0.75rem; text-decoration:none; color:#38bdf8" title="Open in YouTube Studio">
            🛠 Studio ↗
          </a>
        </td>
        <td>
          <div style="display:flex; gap:6px">
            ${isScheduled ? `
              <button class="secondary" style="padding:4px 8px; font-size:0.75rem; border-color:#a855f7; color:#c084fc" onclick="openScheduleModal(${c.id}, true)" title="Change scheduled upload date/time on YouTube">
                ✏️ Reschedule
              </button>
            ` : ''}
            <button class="danger" style="padding:4px 8px; font-size:0.75rem" onclick="deletePublishClip(${c.id})" title="Delete clip and remove local files">
              🗑
            </button>
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

function updateSchedulerBadge() {
  const badge = $('#navScheduledCount');
  if (!badge) return;
  const count = schedulerAllClips.filter(c => c.status === 'scheduled').length;
  if (count > 0) {
    badge.textContent = count;
    badge.style.display = 'inline-block';
  } else {
    badge.style.display = 'none';
  }
}

// ==========================================
// INSTAGRAM REELS SCHEDULER & PUBLISHER
// ==========================================
let igCalendarFilter = 'all';
let igAllReels = [];
let igSeriesList = [];
let igActiveSetClips = [];

async function loadInstagramView() {
  if (!$('#igStatusBanner')) return;
  try {
    const sRes = await fetch('/api/instagram/status');
    if (sRes.ok) {
      const data = await sRes.json();
      const nameEl = $('#igAccountName');
      const textEl = $('#igAccountStatusText');
      if (data.configured && data.connection && data.connection.connected) {
        if (nameEl) nameEl.textContent = `🟢 Connected: @${data.connection.username || data.account_id}`;
        if (textEl) textEl.textContent = `Meta Graph API verified. Direct Reels publishing and cloud scheduling active.`;
      } else {
        if (nameEl) nameEl.textContent = `📱 Creator Studio Bridge Active`;
        if (textEl) textEl.textContent = data.connection?.message || 'Ready to auto-schedule Reels calendar & generate 1-click packages for Meta Business Suite.';
      }
    }
  } catch (err) {
    console.warn('Could not load Instagram status:', err);
  }

  try {
    const serRes = await fetch('/api/series');
    if (serRes.ok) {
      igSeriesList = await serRes.json();
      populateIgSeriesDropdown();
      populateIgSetsDropdown();
      await loadIgSetClips();
    }
  } catch (err) {
    console.warn('Could not load series for Instagram:', err);
  }

  const startDateInput = $('#igBatchStartDate');
  if (startDateInput && !startDateInput.value) {
    const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
    const yr = tomorrow.getFullYear();
    const mo = String(tomorrow.getMonth() + 1).padStart(2, '0');
    const da = String(tomorrow.getDate()).padStart(2, '0');
    startDateInput.value = `${yr}-${mo}-${da}`;
  }

  await refreshInstagramReelsList();
}

async function refreshInstagramReelsList() {
  try {
    const rRes = await fetch('/api/instagram/reels');
    if (rRes.ok) {
      igAllReels = await rRes.json();
      renderInstagramCalendar();
      updateInstagramBadge();
    }
  } catch (err) {
    console.warn('Could not load Instagram reels calendar:', err);
  }

  try {
    const cRes = await fetch('/api/clips');
    if (cRes.ok) {
      const allClips = await cRes.json();
      populateSingleIgClipDropdown(allClips);
    }
  } catch (err) {
    console.warn('Could not load clips for single Instagram dropdown:', err);
  }
}

function populateIgSeriesDropdown() {
  const sel = $('#igSeriesSelect');
  if (!sel || !igSeriesList || igSeriesList.length === 0) return;

  if (!currentActiveSeriesId) {
    const active = igSeriesList.find(s => s.total_clips_generated > 0) || igSeriesList[0];
    currentActiveSeriesId = active ? active.id : igSeriesList[0].id;
  }

  sel.innerHTML = igSeriesList.map(s => `
    <option value="${s.id}" ${s.id === currentActiveSeriesId ? 'selected' : ''}>
      ${s.title} (${s.total_clips_generated || 0} Shorts)
    </option>
  `).join('');
}

function populateIgSetsDropdown() {
  const sel = $('#igSetSelect');
  if (!sel) return;

  const currentSeries = igSeriesList.find(s => s.id === currentActiveSeriesId);
  if (!currentSeries || !currentSeries.sets_summary || currentSeries.sets_summary.length === 0) {
    sel.innerHTML = '<option value="1">Set #1 (No clips yet)</option>';
    currentActiveSetNumber = 1;
    return;
  }

  const availableSets = currentSeries.sets_summary.map(s => s.set_number);
  if (!availableSets.includes(currentActiveSetNumber)) {
    currentActiveSetNumber = currentSeries.active_set_number || availableSets[0] || 1;
  }

  sel.innerHTML = currentSeries.sets_summary.map(s => `
    <option value="${s.set_number}" ${s.set_number === currentActiveSetNumber ? 'selected' : ''}>
      Set #${s.set_number} (${s.parts_label} · ${s.total_clips} Shorts)
    </option>
  `).join('');
}

async function onIgSeriesChanged() {
  const sel = $('#igSeriesSelect');
  const newSeriesId = parseInt(sel?.value, 10);
  if (!newSeriesId) return;
  currentActiveSeriesId = newSeriesId;
  try {
    const sRes = await fetch(`/api/series/${currentActiveSeriesId}`);
    if (sRes.ok) {
      const fullSeries = await sRes.json();
      const idx = igSeriesList.findIndex(s => s.id === currentActiveSeriesId);
      if (idx >= 0) igSeriesList[idx] = fullSeries;
      populateIgSetsDropdown();
      await loadIgSetClips();
    }
  } catch (e) {
    console.error('Error switching Instagram series:', e);
  }
}

async function onIgSetChanged() {
  const sel = $('#igSetSelect');
  const newSetNum = parseInt(sel?.value, 10);
  if (!newSetNum) return;
  currentActiveSetNumber = newSetNum;
  await loadIgSetClips();
}

async function loadIgSetClips() {
  if (!currentActiveSeriesId) return;
  try {
    const res = await fetch(`/api/series/${currentActiveSeriesId}/clips?set_number=${currentActiveSetNumber}`);
    if (res.ok) {
      igActiveSetClips = await res.json();
    } else {
      igActiveSetClips = [];
    }
  } catch (err) {
    console.error('Failed to load Instagram set clips:', err);
    igActiveSetClips = [];
  }

  const clipCount = igActiveSetClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  const titleEl = $('#igBatchTitle');
  if (titleEl) titleEl.textContent = `🚀 Auto-Schedule Reels Set #${currentActiveSetNumber} (${clipCount} Parts / ${daysCount} Days)`;

  const subtitleEl = $('#igBatchSubtitle');
  if (subtitleEl) subtitleEl.textContent = `Distribute all ${clipCount} episodes of Set #${currentActiveSetNumber} across the next ${daysCount} days as Instagram Reels (2 parts per day: morning & evening).`;

  const badgeEl = $('#igActiveSetBadge');
  if (badgeEl) badgeEl.textContent = `Set #${currentActiveSetNumber} (${clipCount} Parts · ${daysCount} Days)`;

  const previewLabel = $('#igBatchPreviewLabel');
  if (previewLabel) previewLabel.textContent = `${daysCount}-Day Automated Reels Release Schedule Preview (${clipCount} Parts)`;

  const btn = $('#btnIgConfirmBatchSchedule');
  if (btn) {
    btn.textContent = `🚀 Schedule Reels Set #${currentActiveSetNumber} (${clipCount} Reels across ${daysCount} Days)`;
    btn.disabled = (clipCount === 0);
  }

  updateIgBatchSchedulePreview();
}

function updateIgBatchSchedulePreview() {
  const startDateStr = $('#igBatchStartDate')?.value;
  const morningTime = $('#igBatchMorningTime')?.value || '06:30';
  const eveningTime = $('#igBatchEveningTime')?.value || '19:30';
  const previewBox = $('#igBatchPreviewList');
  if (!startDateStr || !previewBox) return;

  if (!igActiveSetClips || igActiveSetClips.length === 0) {
    previewBox.innerHTML = `<div class="muted" style="text-align:center; padding:15px">No clips found for Set #${currentActiveSetNumber}. Generate clips in Serial Splitter first.</div>`;
    return;
  }

  const baseDate = new Date(`${startDateStr}T00:00:00`);
  let lines = [];

  igActiveSetClips.forEach((c, idx) => {
    const partNo = c.series_part_number || (idx + 1);
    const dayOffset = Math.floor(idx / 2);
    const isEvening = (idx % 2) === 1;
    const timeStr = isEvening ? eveningTime : morningTime;
    const slotLabel = isEvening ? 'Slot 2 (Evening Peak)' : 'Slot 1 (Morning)';
    const d = new Date(baseDate.getTime() + dayOffset * 24 * 3600 * 1000);
    const dateFormatted = d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
    const clipTitle = c.selected_title || `Short #${c.id}`;

    lines.push(`
      <div style="display:flex; justify-content:space-between; align-items:center; padding:5px 8px; border-bottom:1px solid #1e2436; font-size:0.8rem">
        <span style="color:#f472b6; font-weight:700">★ PART ${partNo} ★ <span style="color:#94a3b8; font-weight:normal; font-size:0.75rem">(${clipTitle.length > 25 ? clipTitle.slice(0, 25) + '…' : clipTitle})</span></span>
        <span style="color:#e2e8f0; font-family:monospace">${dateFormatted} @ ${timeStr}</span>
        <span style="color:#e1306c; font-size:0.75rem">${slotLabel}</span>
      </div>
    `);
  });
  previewBox.innerHTML = lines.join('');
}

async function confirmIgBatchScheduleSet() {
  if (!currentActiveSeriesId) {
    alert('No active series found. Please ingest or select a stream series first.');
    return;
  }
  const startDateStr = $('#igBatchStartDate')?.value;
  const morningTime = $('#igBatchMorningTime')?.value || '06:30';
  const eveningTime = $('#igBatchEveningTime')?.value || '19:30';
  const tzOffset = new Date().getTimezoneOffset();

  if (!startDateStr) {
    alert('Please choose a starting date.');
    return;
  }

  const clipCount = igActiveSetClips.length;
  const daysCount = Math.max(1, Math.ceil(clipCount / 2));

  if (!confirm(`🚀 Auto-Schedule Set #${currentActiveSetNumber} (${clipCount} Instagram Reels across ${daysCount} Days)?\n\n- Starts: ${startDateStr}\n- Slots: ${morningTime} & ${eveningTime}\n- Local Timezone: UTC${tzOffset <= 0 ? '+' : '-'}${Math.floor(Math.abs(tzOffset)/60)}:${String(Math.abs(tzOffset)%60).padStart(2,'0')}\n\nReels will be organized on your Instagram Release Calendar with 1-click Meta Business Suite bridge!`)) {
    return;
  }

  const btn = $('#btnIgConfirmBatchSchedule');
  if (btn) {
    btn.disabled = true;
    btn.textContent = `⏳ Scheduling ${clipCount} Reels...`;
  }

  try {
    const res = await fetch(`/api/instagram/schedule-set/${currentActiveSeriesId}/${currentActiveSetNumber}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_date: startDateStr,
        morning_time: morningTime,
        evening_time: eveningTime,
        timezone_offset_minutes: tzOffset
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Failed to auto-schedule Instagram Reels set');

    alert(`🎉 Success!\n\n${data.message || `Scheduled: ${data.scheduled_count} Instagram Reels.`}`);
    await refreshInstagramReelsList();
  } catch (err) {
    alert(`Instagram schedule error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = `🚀 Schedule Reels Set #${currentActiveSetNumber} (${clipCount} Reels across ${daysCount} Days)`;
    }
  }
}

function populateSingleIgClipDropdown(allClips) {
  const sel = $('#singleIgClipSelect');
  if (!sel) return;
  const candidates = (allClips || []).filter(c => 
    c.status === 'approved' || c.status === 'scheduled' || c.has_rendered_video || c.rendered_video_url || c.rendered_video_name
  );
  let opts = ['<option value="">-- Choose an Approved Short --</option>'];
  candidates.forEach(c => {
    const badge = c.series_part_number ? `[Part ${c.series_part_number}] ` : '';
    const statusTag = c.instagram_status === 'scheduled' ? ' (Reel Scheduled)' : '';
    opts.push(`<option value="${c.id}">${badge}${c.selected_title || 'Short #' + c.id}${statusTag}</option>`);
  });
  sel.innerHTML = opts.join('');
}

async function onSingleIgClipSelectChange() {
  const sel = $('#singleIgClipSelect');
  const clipId = parseInt(sel?.value, 10);
  if (!clipId) return;

  try {
    const res = await fetch(`/api/clips/${clipId}/instagram-package`);
    if (res.ok) {
      const data = await res.json();
      const capEl = $('#singleIgCaption');
      if (capEl) capEl.value = data.caption || '';
    }
  } catch (e) {
    console.error('Error fetching Instagram package:', e);
  }

  const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
  const yr = tomorrow.getFullYear();
  const mo = String(tomorrow.getMonth() + 1).padStart(2, '0');
  const da = String(tomorrow.getDate()).padStart(2, '0');
  const dEl = $('#singleIgDate');
  if (dEl && !dEl.value) dEl.value = `${yr}-${mo}-${da}`;
}

function copyCurrentIgCaption() {
  const cap = $('#singleIgCaption')?.value;
  if (!cap) {
    alert('No caption to copy! Select a Short first.');
    return;
  }
  navigator.clipboard.writeText(cap).then(() => {
    alert('📋 Instagram caption & viral hashtags copied to clipboard!\n\nReady to paste into Instagram app or Meta Business Suite.');
  }).catch(() => {
    alert('Could not copy automatically. Please copy the text directly from the box.');
  });
}

async function confirmSingleIgSchedule() {
  const sel = $('#singleIgClipSelect');
  const clipId = parseInt(sel?.value, 10);
  if (!clipId) {
    alert('Please choose a Short for Instagram.');
    return;
  }
  const dVal = $('#singleIgDate')?.value;
  const tVal = $('#singleIgTime')?.value;
  const cap = $('#singleIgCaption')?.value;

  if (!dVal || !tVal) {
    alert('Please pick both date and time for the Reel.');
    return;
  }

  const isoTarget = new Date(`${dVal}T${tVal}:00`).toISOString();
  const btn = $('#btnSingleIgConfirm');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Scheduling Reel...';
  }

  try {
    const res = await fetch(`/api/clips/${clipId}/instagram-publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        caption: cap,
        scheduled_at: isoTarget
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Instagram schedule failed');

    alert(`🎉 Instagram Reel scheduled!\n\nRelease time: ${isoTarget}\n\n${data.message}`);
    await refreshInstagramReelsList();
  } catch (err) {
    alert(`Instagram scheduling error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '📸 Schedule Instagram Reel';
    }
  }
}

async function testInstagramConnection() {
  try {
    const res = await fetch('/api/instagram/test-connection', { method: 'POST' });
    const data = await res.json();
    alert(`📸 Instagram Connection Test:\n\n${data.message}`);
    loadInstagramView();
  } catch (err) {
    alert(`Test error: ${err.message}`);
  }
}

function filterIgCalendar(filter) {
  igCalendarFilter = filter;
  renderInstagramCalendar();
}

function renderInstagramCalendar() {
  const tbody = $('#igTableBody');
  if (!tbody) return;

  let reels = (igAllReels || []).filter(c => {
    if (igCalendarFilter === 'scheduled') return c.status === 'scheduled';
    if (igCalendarFilter === 'published') return c.status === 'published';
    return true;
  });

  if (reels.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted" style="text-align:center; padding:28px">No ${igCalendarFilter === 'all' ? 'scheduled or published' : igCalendarFilter} Instagram Reels yet. Use the controls above to auto-schedule your Reels!</td></tr>`;
    return;
  }

  reels.sort((a, b) => new Date(a.scheduled_at || 0) - new Date(b.scheduled_at || 0));

  tbody.innerHTML = reels.map(c => {
    const isScheduled = c.status === 'scheduled';
    const isPublished = c.status === 'published';
    const thumbUrl = c.thumbnail_name ? `/api/media/thumbnails/${c.thumbnail_name}` : '';
    const schedDateStr = c.scheduled_at ? formatDateTime(c.scheduled_at) : '—';
    const partBadge = c.series_part_number ? `<span style="background:linear-gradient(135deg, #e1306c, #833ab4); color:#fff; font-size:0.7rem; font-weight:700; padding:2px 6px; border-radius:4px; margin-right:6px">PART ${c.series_part_number}</span>` : '';

    return `
      <tr>
        <td style="width:70px">
          ${thumbUrl ? `<img src="${thumbUrl}" style="width:48px; aspect-ratio:9/16; object-fit:cover; border-radius:6px; border:1px solid #2e3552">` : '<div style="width:48px; aspect-ratio:9/16; background:#1e2436; border-radius:6px"></div>'}
        </td>
        <td>
          <div style="font-weight:600; color:#fff; font-size:0.9rem">${partBadge}${c.title || 'Reel #' + c.id}</div>
          <div style="font-size:0.75rem; color:#94a3b8; margin-top:2px">${c.duration_seconds?.toFixed(1)}s • 9:16 Vertical HD</div>
        </td>
        <td>
          <div style="font-family:monospace; font-size:0.85rem; color:#f472b6">${schedDateStr}</div>
          <div style="font-size:0.75rem; color:#e1306c">📱 Instagram Reels Cadence</div>
        </td>
        <td>
          <span class="sched-badge ${isScheduled ? 'scheduled' : (isPublished ? 'published' : 'ready')}" style="border-color:#e1306c; color:#f472b6">
            ${isScheduled ? '⏰ Reel Scheduled' : (isPublished ? '✓ Live on IG' : c.status)}
          </span>
        </td>
        <td>
          <a href="https://business.facebook.com/latest/reels_composer" target="_blank" class="button secondary" style="padding:4px 8px; font-size:0.75rem; text-decoration:none; color:#f472b6" title="Open Meta Business Suite composer">
            🛠 Meta Composer ↗
          </a>
        </td>
        <td>
          <div style="display:flex; gap:6px">
            <button class="secondary" style="padding:4px 8px; font-size:0.75rem" onclick="copyReelCaptionText(${c.id})" title="Copy Caption & Tags">
              📋 Copy
            </button>
            <a href="${c.video_url || '#'}" download class="button ghost" style="padding:4px 8px; font-size:0.75rem; color:#38bdf8; text-decoration:none" title="Download 9:16 Reel Video">
              ⤓ Reel
            </a>
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

function copyReelCaptionText(clipId) {
  const item = (igAllReels || []).find(x => x.id === clipId);
  if (item && item.caption) {
    navigator.clipboard.writeText(item.caption).then(() => {
      alert(`📋 Copied Caption & Hashtags for Short #${clipId} to clipboard!`);
    });
  }
}

function updateInstagramBadge() {
  const badge = $('#navInstagramCount');
  if (!badge) return;
  const count = (igAllReels || []).filter(c => c.status === 'scheduled').length;
  if (count > 0) {
    badge.textContent = count;
    badge.style.display = 'inline-block';
  } else {
    badge.style.display = 'none';
  }
}

// ==========================================
// Instagram Export & Publish Studio
// ==========================================
let currentIgModalClipId = null;

async function loadInstagramPublishClips() {
  const tbody = $('#igPublishTableBody');
  if (!tbody) return;
  try {
    const res = await fetch('/api/clips');
    const clips = await res.json();
    const approved = clips.filter(c => c.status === 'approved' || c.status === 'published' || c.status === 'scheduled');

    if (approved.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted" style="text-align:center; padding:32px">No approved 9:16 vertical shorts found. Approve clips in the Approval Centre first.</td></tr>';
      return;
    }

    tbody.innerHTML = approved.map(c => {
      const isIgPublished = c.instagram_status === 'published';
      const isIgScheduled = c.instagram_status === 'scheduled' || (c.instagram_scheduled_at && !isIgPublished);
      const isRendered = Boolean(c.rendered_video_name);

      let statusBadge = '<span class="badge" style="background:rgba(56,189,248,0.15); color:#38bdf8">Ready for Instagram</span>';
      if (isIgPublished) {
        statusBadge = '<span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399">✓ Live on Instagram</span>';
      } else if (isIgScheduled) {
        const schedTime = c.instagram_scheduled_at ? formatDateTime(c.instagram_scheduled_at) : 'Scheduled';
        statusBadge = `<span class="badge" style="background:rgba(192,132,252,0.2); color:#c084fc">⏰ Scheduled: ${schedTime}</span>`;
      }

      return `
        <tr>
          <td>
            <div style="width:52px; height:80px; background:#0f111a; border-radius:6px; overflow:hidden; display:flex; align-items:center; justify-content:center; cursor:pointer" onclick="openEditModal(${c.id})" title="Click to preview Short">
              ${c.thumbnail_name ? `
                <img src="/api/media/generated/${escapeHtml(c.thumbnail_name)}" style="width:100%; height:100%; object-fit:cover">
              ` : `
                <span style="font-size:1.2rem">▶</span>
              `}
            </div>
          </td>
          <td>
            <div>
              ${c.series_part_number ? `
                <span class="badge" style="background:#8b5cf6; color:#fff; font-size:0.7rem; padding:2px 6px; border-radius:4px; margin-right:6px">PART #${c.series_part_number}</span>
              ` : ''}
              <strong style="color:#fff; font-size:0.9rem">${escapeHtml(c.selected_title || 'Untitled Short')}</strong>
            </div>
            <p class="muted" style="font-size:0.75rem; margin:4px 0 0 0; max-width:380px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap">
              ${escapeHtml(c.description || 'No description')}
            </p>
          </td>
          <td>
            <span style="font-size:0.85rem">${c.duration_seconds ? `${Math.round(c.duration_seconds)}s` : '--'}</span>
            <span class="muted" style="display:block; font-size:0.72rem">9:16 Vertical</span>
          </td>
          <td>
            ${statusBadge}
          </td>
          <td>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap">
              ${isRendered ? `
                <a href="/api/media/generated/${escapeHtml(c.rendered_video_name)}" download class="button ghost" style="padding:6px 10px; font-size:0.8rem; text-decoration:none" title="Download 1080x1920 MP4">
                  ⬇ MP4
                </a>
              ` : ''}
              <button class="secondary" style="padding:6px 10px; font-size:0.8rem" onclick="copyInstagramCaptionForClip(${c.id})" title="Copy title, description, and hashtags for Instagram">
                📋 Copy Caption
              </button>
            </div>
          </td>
          <td>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap">
              ${isIgPublished ? `
                ${c.instagram_url ? `
                  <a href="${c.instagram_url}" target="_blank" class="primary" style="background:#10b981; text-decoration:none; display:inline-flex; align-items:center; gap:4px; padding:6px 10px; font-size:0.8rem; border-radius:6px; color:#fff">
                    ✓ Watch Reel
                  </a>
                ` : `
                  <span class="badge" style="background:rgba(16,185,129,0.2); color:#34d399; font-size:0.8rem">✓ Published</span>
                `}
              ` : (isIgScheduled ? `
                <button class="secondary" style="padding:6px 10px; font-size:0.8rem; border-color:#e1306c; color:#f472b6" onclick="openIgScheduleModal(${c.id}, true)">
                  ✏️ Reschedule
                </button>
                <a href="https://business.facebook.com/latest/reels_composer" target="_blank" class="button ghost" style="padding:6px 8px; font-size:0.8rem; text-decoration:none; color:#f472b6">
                  🚀 Composer
                </a>
              ` : `
                <button class="primary" style="background:#e1306c; padding:6px 10px; font-size:0.8rem" onclick="publishIgClipNow(${c.id})">
                  📸 Publish Reel
                </button>
                <button class="secondary" style="padding:6px 10px; font-size:0.8rem; border-color:#8b5cf6; color:#c4b5fd" onclick="openIgScheduleModal(${c.id}, false)">
                  ⏰ Schedule
                </button>
              `)}
              <button class="danger" style="padding:6px 10px; font-size:0.8rem" onclick="deletePublishClip(${c.id})" title="Delete clip and remove local files to free disk space">
                🗑
              </button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" style="color:#ef4444; padding:20px">Error loading Instagram export list: ${err.message}</td></tr>`;
  }
}

async function openIgScheduleModal(clipId, isReschedule = false) {
  currentIgModalClipId = clipId;
  const modal = $('#scheduleIgModal');
  if (!modal) return;

  try {
    const pkgRes = await fetch(`/api/clips/${clipId}/instagram-package`);
    const pkg = await pkgRes.json();
    if ($('#schedIgClipTitleDisplay')) $('#schedIgClipTitleDisplay').textContent = pkg.title || `Short #${clipId}`;
    if ($('#clipIgSchedCaption')) $('#clipIgSchedCaption').value = pkg.caption || '';
    
    // Set default date/time
    let targetDt = new Date(Date.now() + 24 * 3600 * 1000);
    if (pkg.scheduled_at) {
      targetDt = new Date(pkg.scheduled_at);
    }
    const yr = targetDt.getFullYear();
    const mo = String(targetDt.getMonth() + 1).padStart(2, '0');
    const da = String(targetDt.getDate()).padStart(2, '0');
    const hh = String(targetDt.getHours()).padStart(2, '0');
    const mm = String(targetDt.getMinutes()).padStart(2, '0');

    if ($('#clipIgSchedDate')) $('#clipIgSchedDate').value = `${yr}-${mo}-${da}`;
    if ($('#clipIgSchedTime')) $('#clipIgSchedTime').value = `${hh}:${mm}` === '00:00' ? '06:30' : `${hh}:${mm}`;

    if ($('#schedIgModalTitle')) $('#schedIgModalTitle').textContent = isReschedule ? '✏️ Reschedule Instagram Reel' : '📸 Schedule Instagram Reel';
    modal.style.display = 'flex';
  } catch (err) {
    alert('Error preparing Instagram Reel: ' + err.message);
  }
}

function closeScheduleIgModal() {
  const modal = $('#scheduleIgModal');
  if (modal) modal.style.display = 'none';
  currentIgModalClipId = null;
}

function setIgModalPreset(daysAhead, timeStr) {
  const target = new Date(Date.now() + daysAhead * 24 * 3600 * 1000);
  const yr = target.getFullYear();
  const mo = String(target.getMonth() + 1).padStart(2, '0');
  const da = String(target.getDate()).padStart(2, '0');
  if ($('#clipIgSchedDate')) $('#clipIgSchedDate').value = `${yr}-${mo}-${da}`;
  if ($('#clipIgSchedTime')) $('#clipIgSchedTime').value = timeStr;
}

async function copyIgModalCaptionAndOpenMeta() {
  const cap = $('#clipIgSchedCaption')?.value;
  if (cap) {
    try {
      await navigator.clipboard.writeText(cap);
      alert('📋 Instagram caption copied to clipboard!\nOpening Meta Reels Composer...');
    } catch (_) {}
  }
  window.open('https://business.facebook.com/latest/reels_composer', '_blank');
}

async function confirmIgModalSchedule() {
  if (!currentIgModalClipId) return;
  const dVal = $('#clipIgSchedDate')?.value;
  const tVal = $('#clipIgSchedTime')?.value;
  const cap = $('#clipIgSchedCaption')?.value;

  if (!dVal || !tVal) {
    alert('Please pick both date and time for the Reel.');
    return;
  }

  const isoTarget = new Date(`${dVal}T${tVal}:00`).toISOString();
  const btn = $('#btnConfirmIgModal');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Scheduling...';
  }

  try {
    const res = await fetch(`/api/clips/${currentIgModalClipId}/instagram-publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        caption: cap,
        scheduled_at: isoTarget
      })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Instagram schedule failed');

    alert(`🎉 Instagram Reel scheduled!\n\nRelease time: ${isoTarget}\n\n${data.message}`);
    closeScheduleIgModal();
    if (activeTab === 'ig-publish') loadInstagramPublishClips();
    if (activeTab === 'instagram') loadInstagramView();
    updateInstagramBadge();
  } catch (err) {
    alert(`Instagram schedule error: ${err.message}`);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '📸 Confirm & Schedule Reel';
    }
  }
}

async function testB2StorageConnection() {
  try {
    const res = await fetch('/api/instagram/test-b2', { method: 'POST' });
    const data = await res.json();
    alert(`☁️ Backblaze B2 Connection Test:\n\n${data.message || data.detail || 'Unexpected response (restart ClipRush server if needed).'}`);
  } catch (err) {
    alert(`Backblaze B2 test error: ${err.message}`);
  }
}

async function publishIgClipNow(clipId) {
  if (!confirm('Upload to Backblaze B2 and publish this Reel directly to Instagram now?\n\n(The temporary Backblaze B2 cloud file will be automatically deleted once Instagram publishes it. Your local MP4 stays safe for YouTube.)')) return;
  try {
    const res = await fetch(`/api/clips/${clipId}/instagram-publish`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({})
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Publish failed');
    alert(`${data.message}\n\nReel URL: ${data.instagram_url || 'Check your Instagram profile'}`);
    if (activeTab === 'ig-publish') loadInstagramPublishClips();
    if (activeTab === 'instagram') loadInstagramView();
    updateInstagramBadge();
  } catch (err) {
    alert('❌ Instagram direct publish failed:\n\n' + err.message);
  }
}

async function copyInstagramCaptionForClip(clipId) {
  try {
    const res = await fetch(`/api/clips/${clipId}/instagram-package`);
    const data = await res.json();
    await navigator.clipboard.writeText(data.caption);
    alert('📋 Instagram caption & viral hashtags copied to clipboard!\n\nReady to paste into Meta Business Suite or Instagram.');
  } catch (e) {
    alert('Error copying caption: ' + e.message);
  }
}

async function openRenderedFolder() {
  try {
    await fetch('/api/clips/open-folder', { method: 'POST' });
  } catch (e) {
    alert('Folder path: c:\\Users\\rushi\\Downloads\\Cliprush\\videos\\generated\\series');
  }
}

// Initial Boot
checkEngineHealth();
refreshDashboard();
setInterval(refreshDashboard, 5000);
setInterval(checkEngineHealth, 15000);

// Close modals on clicking dark backdrop overlay
document.querySelectorAll('.modal-overlay, .modal-backdrop').forEach(overlay => {
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) {
      if (overlay.id === 'editModal') closeEditModal();
      else if (overlay.id === 'scheduleModal') closeScheduleModal();
      else if (overlay.id === 'batchScheduleModal') closeBatchScheduleModal();
      else if (overlay.id === 'scheduleIgModal') closeScheduleIgModal();
      else {
        overlay.classList.remove('open');
        overlay.classList.remove('active');
        overlay.style.display = 'none';
      }
    }
  });
});
